"""The rainfall adapter: one bronze schema, providers chosen in config (PRD §8, §15).

Swapping provider (IMERG Early today; GSMaP if JAXA restores it) touches no dbt model and
no web code: every provider returns a RainFrame of half-hourly or hourly AOI cells.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import pandas as pd
import pandera.pandas as pa
import yaml

from floodlens.lake import read_bronze, write_bronze
from floodlens.schemas import UTC, lat_col, lon_col
from floodlens.settings import Settings

FIRST_LOOKBACK = timedelta(hours=8)  # = rain max age: older rain never shows as "now"


class MissingCredentials(Exception):
    """A provider's credential env var is unset."""


RainFrame = pa.DataFrameSchema(
    {
        "obs_start": pa.Column(UTC),
        "obs_end": pa.Column(UTC),
        "cell_lon": lon_col(),
        "cell_lat": lat_col(),
        # NaN = missing at the source (never 0: missing rain is not zero rain).
        "rain_mm": pa.Column(float, pa.Check.ge(0), nullable=True),
        "provider": pa.Column(str),
    },
    strict=True,
)


def validate(df: pd.DataFrame) -> pd.DataFrame:
    """RainFrame check after unifying time resolution (pandas 3 may build us, not ns).
    Naive times stay naive, so the schema still rejects them."""
    out = df.reset_index(drop=True).copy()
    for c in ("obs_start", "obs_end"):
        out[c] = out[c].dt.as_unit("ns")
    return RainFrame.validate(out, lazy=True)


def _imerg_early(since: datetime) -> pd.DataFrame:
    from floodlens.ingest import imerg  # imerg imports MissingCredentials from here

    return imerg.fetch(since)


PROVIDERS: dict[str, Callable[[datetime], pd.DataFrame]] = {"imerg_early": _imerg_early}


def provider_name(path: Path = Path("config/sources.yaml")) -> str:
    return str(yaml.safe_load(path.read_text(encoding="utf8"))["rainfall"]["provider"])


def ingest(settings: Settings, con: duckdb.DuckDBPyConnection) -> int:
    """New rain since the newest obs_end in bronze (first run: run_ts - 8 h)."""
    fetch = PROVIDERS[provider_name()]
    done = read_bronze(con, settings, "rain")
    since = pd.Timestamp(settings.run_ts) - FIRST_LOOKBACK
    if done is not None and not done.empty:
        since = max(since, pd.Timestamp(done["obs_end"].max()))
    df = fetch(since.to_pydatetime())
    df = df[df.obs_end <= pd.Timestamp(settings.run_ts)]
    if df.empty:
        return 0  # nothing new: keep this hour's partition (a same-hour retry must not wipe it)
    df = validate(df)
    write_bronze(con, settings, "rain", df)
    return len(df)
