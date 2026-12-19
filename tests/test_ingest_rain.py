import math
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd
import pandera.pandas as pa
import pytest
import respx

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
        imerg.fetch(pd.Timestamp("2026-12-18T00:00Z").to_pydatetime(), set())


def test_ingest_fetches_late_half_hours(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """IMERG publishes half-hours out of order: every run looks back 32 h and skips only the
    half-hours already in bronze; a same-hour retry adds rows instead of replacing them."""
    newest = pd.Timestamp(settings.run_ts) - timedelta(hours=5)
    late = newest - timedelta(hours=1)
    published = [newest]
    calls: list[tuple[datetime, set[pd.Timestamp]]] = []

    def fake(since: datetime, known: set[pd.Timestamp]) -> pd.DataFrame:
        calls.append((since, set(known)))
        frames = [_frame(t) for t in published if t not in known]
        return pd.concat(frames) if frames else _frame(newest).iloc[:0]

    monkeypatch.setattr(rain, "provider_name", lambda: "fake")
    monkeypatch.setitem(rain.PROVIDERS, "fake", fake)
    con = connect(settings)
    assert rain.ingest(settings, con) == 1
    published.append(late)  # arrives after the first run, same hour
    assert rain.ingest(settings, con) == 1
    assert rain.ingest(settings, con) == 0
    assert all(
        pd.Timestamp(c[0]) == pd.Timestamp(settings.run_ts) - timedelta(hours=32) for c in calls
    )
    assert calls[1][1] == {newest}
    df = read_bronze(con, settings, "rain")
    assert df is not None and sorted(df.obs_end) == [late, newest]


SUBSET = Path("tests/fixtures/imerg/subset_20261218T1700Z.csv")


def test_aoi_index_ranges() -> None:
    assert imerg.aoi_indices((106.30, -6.90, 107.30, -5.90)) == ((2863, 2872), (831, 840))


def test_parse_real_fixture() -> None:
    df = imerg.parse_subset(SUBSET.read_text(encoding="utf8"))
    assert len(df) == 100  # 10 x 10 cells at 0.1 deg over the AOI
    assert df.cell_lon.min() == 106.35 and df.cell_lat.max() == -5.95
    # Row [0] is lon 106.35; its last value (lat -5.95) is 6.05 mm/h.
    cell = df[(df.cell_lon == 106.35) & (df.cell_lat == -5.95)]
    assert cell.mm_per_h.iloc[0] == pytest.approx(6.05)


def test_missing_is_nan() -> None:
    text = SUBSET.read_text(encoding="utf8").replace(", 6.05", ", -9999.9")
    df = imerg.parse_subset(text)
    cell = df[(df.cell_lon == 106.35) & (df.cell_lat == -5.95)]
    assert math.isnan(cell.mm_per_h.iloc[0])
    assert (df.mm_per_h.dropna() >= 0).all()


def test_fetch_builds_half_hour_frame(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EARTHDATA_TOKEN", "t")
    end = pd.Timestamp("2026-12-18T16:59:59.999Z").to_pydatetime()
    granule = {"end": end, "published": end, "url": "u", "opendap": "https://opendap.example/g"}
    monkeypatch.setattr(imerg.probes, "search_imerg_early", lambda page_size: [granule])
    with respx.mock() as router:
        router.get(url__startswith="https://opendap.example/g.dap.csv").mock(
            return_value=httpx.Response(200, text=SUBSET.read_text(encoding="utf8"))
        )
        df = imerg.fetch(pd.Timestamp("2026-12-18T16:00Z").to_pydatetime(), set())
        known = {pd.Timestamp("2026-12-18T17:00Z")}
        assert imerg.fetch(pd.Timestamp("2026-12-18T16:00Z").to_pydatetime(), known).empty
    assert len(df) == 100
    assert (df.obs_end == pd.Timestamp("2026-12-18T17:00Z")).all()
    assert (df.obs_start == pd.Timestamp("2026-12-18T16:30Z")).all()
    cell = df[(df.cell_lon == 106.35) & (df.cell_lat == -5.95)]
    assert cell.rain_mm.iloc[0] == pytest.approx(3.025)  # 6.05 mm/h over half an hour
    rain.validate(df)


def test_fetch_retries_a_timed_out_half_hour(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EARTHDATA_TOKEN", "t")
    monkeypatch.setattr(imerg, "RETRY_WAIT_S", 0)
    end = pd.Timestamp("2026-12-18T16:59:59.999Z").to_pydatetime()
    granule = {"end": end, "published": end, "url": "u", "opendap": "https://opendap.example/g"}
    monkeypatch.setattr(imerg.probes, "search_imerg_early", lambda page_size: [granule])
    with respx.mock() as router:
        router.get(url__startswith="https://opendap.example/g.dap.csv").mock(
            side_effect=[
                httpx.ReadTimeout("slow"),
                httpx.Response(200, text=SUBSET.read_text(encoding="utf8")),
            ]
        )
        df = imerg.fetch(pd.Timestamp("2026-12-18T16:00Z").to_pydatetime(), set())
    assert len(df) == 100


def test_fetch_retries_a_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A DNS miss or dropped connection is as transient as a timeout."""
    monkeypatch.setenv("EARTHDATA_TOKEN", "t")
    monkeypatch.setattr(imerg, "RETRY_WAIT_S", 0)
    end = pd.Timestamp("2026-12-18T16:59:59.999Z").to_pydatetime()
    granule = {"end": end, "published": end, "url": "u", "opendap": "https://opendap.example/g"}
    monkeypatch.setattr(imerg.probes, "search_imerg_early", lambda page_size: [granule])
    with respx.mock() as router:
        router.get(url__startswith="https://opendap.example/g.dap.csv").mock(
            side_effect=[
                httpx.ConnectError("No address associated with hostname"),
                httpx.Response(200, text=SUBSET.read_text(encoding="utf8")),
            ]
        )
        df = imerg.fetch(pd.Timestamp("2026-12-18T16:00Z").to_pydatetime(), set())
    assert len(df) == 100
