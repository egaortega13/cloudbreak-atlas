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

from floodlens.lake import append_bronze, read_bronze
from floodlens.schemas import UTC, lat_col, lon_col
from floodlens.settings import Settings

# The 24 h rain window ending at the newest data, which may be up to 8 h old (rain max age).
LOOKBACK = timedelta(hours=24 + 8)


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


def _imerg_early(since: datetime, known: set[pd.Timestamp]) -> pd.DataFrame:
    from floodlens.ingest import imerg  # imerg imports MissingCredentials from here

    return imerg.fetch(since, known)


PROVIDERS: dict[str, Callable[[datetime, set[pd.Timestamp]], pd.DataFrame]] = {
    "imerg_early": _imerg_early
}


def provider_name(path: Path = Path("config/sources.yaml")) -> str:
    return str(yaml.safe_load(path.read_text(encoding="utf8"))["rainfall"]["provider"])


def ingest(settings: Settings, con: duckdb.DuckDBPyConnection) -> int:
    """Rain for the last 32 h that is not in bronze yet. Every run looks back the full window:
    IMERG Early publishes half-hours out of order, so a gap can fill in hours later."""
    fetch = PROVIDERS[provider_name()]
    since = pd.Timestamp(settings.run_ts) - LOOKBACK
    done = read_bronze(con, settings, "rain")
    known: set[pd.Timestamp] = set()
    if done is not None and not done.empty:
        known = {pd.Timestamp(t) for t in done.loc[done.obs_end > since, "obs_end"].unique()}
    df = fetch(since.to_pydatetime(), known)
    df = df[df.obs_end <= pd.Timestamp(settings.run_ts)]
    if df.empty:
        return 0  # nothing new: keep this hour's partition as it is
    df = validate(df)
    append_bronze(con, settings, "rain", df)
    return len(df)
