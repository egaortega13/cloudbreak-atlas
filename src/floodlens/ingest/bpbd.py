"""BPBD DKI water levels (credit: BPBD DKI Jakarta / Dinas SDA) -> bronze bpbd_gauges."""

import logging
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import duckdb
import pandas as pd
import yaml

from floodlens import probes
from floodlens.lake import write_bronze
from floodlens.schemas import GaugesSchema
from floodlens.settings import Settings

WIB = ZoneInfo("Asia/Jakarta")
GAUGES = Path("config/gauges.yaml")
COLUMNS = ["gauge_id", "gauge_name", "observed_at", "lon", "lat", "level_cm", "siaga"]
log = logging.getLogger(__name__)


def page_date(page: str) -> date:
    m = re.search(r'id="datetma"[^>]*value="(\d{4}-\d{2}-\d{2})"', page)
    if m is None:
        raise ValueError("BPBD page has no datetma date")
    return date.fromisoformat(m.group(1))


def siaga_severity(siaga: int | None) -> int:
    """Siaga is inverted (1 = most severe): severity 0 (normal/unknown) .. 3."""
    return 0 if siaga is None else 4 - siaga


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def parse_gauges(page: str, gauges_cfg: dict[str, dict[str, Any]]) -> pd.DataFrame:
    day = page_date(page)
    rows = []
    for r in probes.parse_bpbd_levels(page):
        cfg = gauges_cfg.get(r["post"])
        if cfg is None:
            log.warning("BPBD post %r not in %s; skipped", r["post"], GAUGES)
            continue
        local = datetime.combine(day, datetime.strptime(r["time"], "%H:%M").time(), WIB)
        rows.append(
            {
                "gauge_id": _slug(r["post"]),
                "gauge_name": r["post"],
                "observed_at": pd.Timestamp(local).tz_convert("UTC"),
                "lon": cfg.get("lon"),
                "lat": cfg.get("lat"),
                "level_cm": r["level_cm"],
                "siaga": r["siaga"],
            }
        )
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["observed_at"] = pd.to_datetime(df.observed_at, utc=True).astype("datetime64[ns, UTC]")
    for c in ("lon", "lat"):
        df[c] = df[c].astype(float)
    for c in ("level_cm", "siaga"):
        df[c] = df[c].astype("Int64")
    return GaugesSchema.validate(df)


def load_gauges(path: Path = GAUGES) -> dict[str, dict[str, Any]]:
    return yaml.safe_load(path.read_text(encoding="utf8"))["gauges"]  # type: ignore[no-any-return]


def ingest(settings: Settings, con: duckdb.DuckDBPyConnection) -> int:
    df = parse_gauges(probes.fetch_bpbd_waterlevel(), load_gauges())
    write_bronze(con, settings, "bpbd_gauges", df)
    return len(df)
