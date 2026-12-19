"""PetaBencana.id crowd flood reports (CC BY-NC 4.0) -> bronze petabencana_reports."""

from datetime import datetime
from typing import Any

import duckdb
import pandas as pd

from floodlens import probes
from floodlens.feasibility import strip_personal
from floodlens.lake import write_bronze
from floodlens.schemas import LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, ReportsSchema
from floodlens.settings import Settings

ADMINS = ("ID-JK", "ID-JB", "ID-BT")
WINDOW_S = 21600  # 6 h, matches reports_window_hours in method v0
COLUMNS = ["report_id", "observed_at", "lon", "lat", "depth_cm", "source_url"]


def parse_reports(fc: dict[str, Any]) -> pd.DataFrame:
    """Reports inside the AOI bbox, personal fields dropped, validated."""
    rows = []
    for f in fc["features"]:
        p = strip_personal(f)["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        if not (LON_MIN <= lon <= LON_MAX and LAT_MIN <= lat <= LAT_MAX):
            continue
        rows.append(
            {
                "report_id": str(p["pkey"]),
                "observed_at": p["created_at"],
                "lon": float(lon),
                "lat": float(lat),
                "depth_cm": (p.get("report_data") or {}).get("flood_depth"),
                "source_url": f"https://petabencana.id/reports/{p['url']}",
            }
        )
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["observed_at"] = pd.to_datetime(df.observed_at, utc=True).astype("datetime64[ns, UTC]")
    df["lon"] = df.lon.astype(float)
    df["lat"] = df.lat.astype(float)
    df["depth_cm"] = df.depth_cm.astype("Int64")
    df["report_id"] = df.report_id.astype(str)
    df["source_url"] = df.source_url.astype(str)
    return ReportsSchema.validate(df)


def ingest(settings: Settings, con: duckdb.DuckDBPyConnection) -> int:
    parts = [parse_reports(probes.fetch_petabencana_reports(a, seconds=WINDOW_S)) for a in ADMINS]
    df = ReportsSchema.validate(
        pd.concat(parts).drop_duplicates("report_id").reset_index(drop=True)
    )
    write_bronze(con, settings, "petabencana_reports", df)
    return len(df)


def ingest_archive(
    settings: Settings, con: duckdb.DuckDBPyConnection, start: datetime, end: datetime
) -> int:
    """Past reports between start and end (event replay) -> this run's bronze partition."""
    fmt = "%Y-%m-%dT%H:%M:%S+0000"
    parts = [
        parse_reports(probes.fetch_petabencana_archive(a, f"{start:{fmt}}", f"{end:{fmt}}"))
        for a in ADMINS
    ]
    df = ReportsSchema.validate(
        pd.concat(parts).drop_duplicates("report_id").reset_index(drop=True)
    )
    write_bronze(con, settings, "petabencana_reports", df)
    return len(df)
