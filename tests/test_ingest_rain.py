from datetime import datetime, timedelta

import pandas as pd
import pandera.pandas as pa
import pytest

from floodlens.ingest import imerg, rain
from floodlens.lake import connect, read_bronze
from floodlens.settings import Settings


def _frame(end: pd.Timestamp, mm: float = 1.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "obs_start": [end - timedelta(minutes=30)],
            "obs_end": [end],
            "cell_lon": [106.85],
            "cell_lat": [-6.15],
            "rain_mm": [mm],
            "provider": ["fake"],
        }
    )


def test_schema_rejects_negative_rain() -> None:
    with pytest.raises((pa.errors.SchemaError, pa.errors.SchemaErrors)):
        rain.validate(_frame(pd.Timestamp("2026-12-18T17:00Z"), mm=-0.5))


def test_schema_allows_missing_rain() -> None:
    rain.validate(_frame(pd.Timestamp("2026-12-18T17:00Z"), mm=float("nan")))


def test_obs_end_is_utc() -> None:
    naive = _frame(pd.Timestamp("2026-12-18T17:00Z")).assign(
        obs_end=pd.Timestamp("2026-12-18T17:00")
    )
    with pytest.raises((pa.errors.SchemaError, pa.errors.SchemaErrors)):
        rain.validate(naive)


def test_unknown_provider_raises(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rain, "provider_name", lambda: "nope")
    with pytest.raises(KeyError, match="nope"):
        rain.ingest(settings, connect(settings))


def test_missing_token_raises_missing_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EARTHDATA_TOKEN", raising=False)
    with pytest.raises(rain.MissingCredentials):
        imerg.fetch(pd.Timestamp("2026-12-18T00:00Z").to_pydatetime())


def test_ingest_is_incremental(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """since = run_ts - 8 h first, then the newest obs_end in bronze; nothing new, no write."""
    calls: list[datetime] = []
    newest = pd.Timestamp(settings.run_ts) - timedelta(hours=5)

    def fake(since: datetime) -> pd.DataFrame:
        calls.append(since)
        return _frame(newest) if pd.Timestamp(since) < newest else _frame(newest).iloc[:0]

    monkeypatch.setattr(rain, "provider_name", lambda: "fake")
    monkeypatch.setitem(rain.PROVIDERS, "fake", fake)
    con = connect(settings)
    assert rain.ingest(settings, con) == 1
    assert rain.ingest(settings, con) == 0  # same-hour retry
    assert pd.Timestamp(calls[0]) == pd.Timestamp(settings.run_ts) - timedelta(hours=8)
    assert pd.Timestamp(calls[1]) == newest
    df = read_bronze(con, settings, "rain")
    assert df is not None and len(df) == 1
