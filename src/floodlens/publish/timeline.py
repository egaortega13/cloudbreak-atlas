"""Hourly timeline (timeline.json) and kelurahan lookup (places.json) for the web app (PRD §8).

Hour i of a timeline is `start + i h`. A list entry is null where the data does not exist (no
gold run that hour, no IMERG value yet), so the app can say "no data" instead of drawing 0.
"""

from datetime import datetime, timedelta
from typing import Any

import duckdb
import pandas as pd

from floodlens.lake import read_bronze
from floodlens.publish.now import Json, _int, _iso, _latest, _num
from floodlens.settings import Settings

HOURS = 168
STATUS_MART = "kelurahan_status"
PASS_GAP = timedelta(minutes=10)


def _hours(start: datetime, end: datetime) -> list[pd.Timestamp]:
    return list(pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="1h"))


def _files(con: duckdb.DuckDBPyConnection, pattern: str) -> list[str]:
    return [r[0] for r in con.execute(f"select file from glob('{pattern}')").fetchall()]


def _gold(
    con: duckdb.DuckDBPyConnection, settings: Settings, hours: list[pd.Timestamp]
) -> pd.DataFrame:
    """Gold status rows of the window. One glob per UTC day: the mart grows by 24 partitions a
    day, so globbing all of it would get slower forever."""
    days = sorted({h.strftime("%Y%m%d") for h in hours})
    root = f"{settings.lake_root}/gold/{STATUS_MART}"
    files = [f for d in days for f in _files(con, f"{root}/run_ts={d}T*/part.parquet")]
    cols = ["kelurahan_code", "status", "confidence", "report_count_6h", "run_ts"]
    if not files:
        return pd.DataFrame(columns=cols)
    paths = ", ".join(f"'{f}'" for f in files)
    df = con.execute(
        f"select {', '.join(cols)} from read_parquet([{paths}], hive_partitioning = false)"
    ).df()
    df["run_ts"] = pd.to_datetime(df.run_ts, utc=True)
    return df


def _status(gold: pd.DataFrame, hours: list[pd.Timestamp]) -> tuple[list[Any], list[Any]]:
    by_hour = dict(tuple(gold.groupby("run_ts")))
    status: list[Any] = []
    reports: list[Any] = []
    for h in hours:
        rows = by_hour.get(h)
        if rows is None:
            status.append(None)
            reports.append(None)
            continue
        shown = rows[(rows.status > 0) | (rows.confidence != 1)]
        status.append(
            {r.kelurahan_code: [_int(r.status), _int(r.confidence)] for r in shown.itertuples()}
        )
        rep = rows[rows.report_count_6h > 0]
        reports.append({r.kelurahan_code: _int(r.report_count_6h) for r in rep.itertuples()})
    return status, reports


def _mm10(v: Any) -> int | None:
    return None if v is None or pd.isna(v) else round(float(v) * 10)


def _rain(rain: pd.DataFrame | None, hours: list[pd.Timestamp]) -> Json:
    """Rain in the hour ending at each hour, per IMERG cell, in tenths of a mm."""
    if rain is None or rain.empty:
        return {"cells": [], "mm10": [[] for _ in hours]}
    rain = _latest(rain, ["obs_start", "cell_lon", "cell_lat"])
    assert rain is not None
    rain = rain.assign(
        obs_end=pd.to_datetime(rain.obs_end, utc=True),
        cell=[
            f"{lon:.2f},{lat:.2f}" for lon, lat in zip(rain.cell_lon, rain.cell_lat, strict=True)
        ],
    )
    rain = rain[(rain.obs_end > hours[0] - timedelta(hours=1)) & (rain.obs_end <= hours[-1])]
    rain = rain.assign(hour=rain.obs_end.dt.ceil("h"))
    sums: dict[Any, Any] = rain.groupby(["hour", "cell"]).rain_mm.sum(min_count=1).to_dict()
    cells = sorted(rain.cell.unique())
    mm10 = [[_mm10(sums.get((h, c))) for c in cells] for h in hours]
    return {"cells": cells, "mm10": mm10}


def _gauges(gauges: pd.DataFrame | None, start: pd.Timestamp, end: pd.Timestamp) -> list[Json]:
    """Readings from 24 h before the window, so hour 0 also has a latest reading."""
    gauges = _latest(gauges, ["gauge_id", "observed_at"])
    if gauges is None or gauges.empty:
        return []
    gauges = gauges.assign(observed_at=pd.to_datetime(gauges.observed_at, utc=True))
    gauges = gauges[
        (gauges.observed_at > start - timedelta(hours=24)) & (gauges.observed_at <= end)
    ].sort_values(["gauge_id", "observed_at"])
    return [
        {
            "id": gid,
            "name": g.gauge_name.iloc[-1],
            "lon": _num(g.lon.iloc[-1]),
            "lat": _num(g.lat.iloc[-1]),
            "readings": [
                [_iso(r.observed_at), _num(r.level_cm), _num(r.siaga)] for r in g.itertuples()
            ],
        }
        for gid, g in gauges.groupby("gauge_id", sort=True)
    ]


def _reports(reports: pd.DataFrame | None, start: pd.Timestamp, end: pd.Timestamp) -> list[Json]:
    """Location, time, depth and link only: never names, photos or free text (PRD §4)."""
    reports = _latest(reports, ["report_id"])
    if reports is None or reports.empty:
        return []
    reports = reports.assign(observed_at=pd.to_datetime(reports.observed_at, utc=True))
    reports = reports[
        (reports.observed_at > start - timedelta(hours=6)) & (reports.observed_at <= end)
    ].sort_values("observed_at")
    return [
        {"id": str(r.report_id), "time": _iso(r.observed_at), "lon": _num(r.lon),
         "lat": _num(r.lat), "depth_cm": _num(r.depth_cm), "url": r.source_url}
        for r in reports.itertuples()
    ]  # fmt: skip


def _passes(gfm: pd.DataFrame | None, start: pd.Timestamp, end: pd.Timestamp) -> list[str]:
    if gfm is None or gfm.empty:
        return []
    t = pd.to_datetime(gfm.acquired_at, utc=True)
    passes: list[pd.Timestamp] = []
    for x in sorted(set(t[(t > start - timedelta(hours=24)) & (t <= end)])):
        if not passes or x - passes[-1] > PASS_GAP:  # frames of one pass are seconds apart
            passes.append(x)
    return [s for s in map(_iso, passes) if s]


def build_timeline(
    con: duckdb.DuckDBPyConnection, settings: Settings, start: datetime, end: datetime
) -> Json:
    hours = _hours(start, end)
    first, last = hours[0], hours[-1]
    status, reports6h = _status(_gold(con, settings, hours), hours)
    return {
        "method_version": settings.method_version,
        "generated_at": _iso(pd.Timestamp.now(tz="UTC").floor("s")),
        "start": _iso(first),
        "hours": len(hours),
        "status": status,
        "reports6h": reports6h,
        "rain": _rain(read_bronze(con, settings, "rain"), hours),
        "gauges": _gauges(read_bronze(con, settings, "bpbd_gauges"), first, last),
        "reports": _reports(read_bronze(con, settings, "petabencana_reports"), first, last),
        "depth_tiers_cm": settings.method["depth_tiers_cm"],
        "passes": _passes(read_bronze(con, settings, "gfm_kelurahan"), first, last),
    }


def live_timeline(con: duckdb.DuckDBPyConnection, settings: Settings) -> Json:
    return build_timeline(
        con, settings, settings.run_ts - timedelta(hours=HOURS - 1), settings.run_ts
    )


def build_places(con: duckdb.DuckDBPyConnection, settings: Settings) -> Json:
    """Per kelurahan: [name, kecamatan, kabkota, lon, lat, hand_m]. HAND comes from the static
    `kelurahan_hand` table when it has been built (`python -m floodlens kelurahan-hand`)."""
    static = f"{settings.lake_root}/static"
    kel = con.execute(
        "select code, name, kecamatan, kabkota, centroid_lon, centroid_lat "
        f"from read_parquet('{static}/kelurahan.parquet') order by code"
    ).df()
    hand: dict[str, Any] = {}
    if _files(con, f"{static}/kelurahan_hand.parquet"):
        df = con.execute(f"select * from read_parquet('{static}/kelurahan_hand.parquet')").df()
        hand = dict(zip(df.kelurahan_code.tolist(), df.hand_m.tolist(), strict=True))
    return {
        "kelurahan": {
            r.code: [r.name, r.kecamatan, r.kabkota, _num(r.centroid_lon), _num(r.centroid_lat),
                     _num(hand.get(str(r.code)))]
            for r in kel.itertuples()
        }
    }  # fmt: skip
