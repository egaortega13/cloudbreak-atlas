"""Public files for the web app: now.json (NowData contract) and small GeoJSON layers."""

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from shapely import wkt
from shapely.geometry import mapping

from floodlens.lake import connect, read_bronze
from floodlens.settings import Settings

Json = dict[str, Any]
MAX_REPORT_ALERTS = 50


def _iso(ts: Any) -> str | None:
    if ts is None or pd.isna(ts):
        return None
    return pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def _int(x: Any) -> int:
    return int(x)


def _num(x: Any) -> Any:
    """JSON-safe scalar: NaN/NA -> None, numpy -> Python."""
    if x is None or pd.isna(x):
        return None
    if isinstance(x, float) and math.isnan(x):
        return None
    return x.item() if hasattr(x, "item") else x


def _gold(con: duckdb.DuckDBPyConnection, settings: Settings, mart: str) -> pd.DataFrame:
    path = f"{settings.lake_root}/gold/{mart}/run_ts={settings.run_ts:%Y%m%dT%H}/part.parquet"
    return con.execute(f"select * from read_parquet('{path}')").df()


def _latest(df: pd.DataFrame | None, key: list[str]) -> pd.DataFrame | None:
    """One row per key, from the newest ingest partition."""
    if df is None:
        return None
    return df.sort_values("run_ts").drop_duplicates(key, keep="last")


def report_severity(depth_cm: Any, tiers: list[int]) -> int:
    if depth_cm is None or pd.isna(depth_cm) or depth_cm < tiers[0]:
        return 1
    return 2 if depth_cm <= tiers[1] else 3


def gauge_worst(gauges: pd.DataFrame) -> Json | None:
    """Most severe gauge: lowest siaga number (inverted scale), then highest level."""
    g = gauges[gauges.siaga.notna()]
    if g.empty:
        return None
    row = g.sort_values(["siaga", "level_cm"], ascending=[True, False]).iloc[0]
    return {"name": row.gauge_name, "siaga": _int(row.siaga), "level_cm": _num(row.level_cm)}


def _window(df: pd.DataFrame | None, col: str, start: datetime, end: datetime) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame()
    return df[(df[col] > start) & (df[col] <= end)]


def _inputs(con: duckdb.DuckDBPyConnection, settings: Settings) -> dict[str, pd.DataFrame]:
    run_ts = settings.run_ts
    reports = _latest(read_bronze(con, settings, "petabencana_reports"), ["report_id"])
    gauges = _latest(read_bronze(con, settings, "bpbd_gauges"), ["gauge_id", "observed_at"])
    warnings = _latest(read_bronze(con, settings, "bmkg_warnings"), ["warning_id"])
    latest_gauges = _window(gauges, "observed_at", run_ts - timedelta(days=1), run_ts)
    if not latest_gauges.empty:
        latest_gauges = latest_gauges.sort_values("observed_at").drop_duplicates(
            "gauge_id", keep="last"
        )
    active = pd.DataFrame() if warnings is None else warnings
    if not active.empty:
        active = active[(active.sent_at <= run_ts) & (active.expires_at > run_ts)]
    return {
        "reports_24h": _window(reports, "observed_at", run_ts - timedelta(hours=24), run_ts),
        "reports_window": _window(
            reports,
            "observed_at",
            run_ts - timedelta(hours=settings.method["reports_window_hours"]),
            run_ts,
        ),
        "gauges": latest_gauges,
        "warnings": active,
    }


def _alerts(inputs: dict[str, pd.DataFrame], tiers: list[int]) -> list[Json]:
    alerts: list[Json] = []
    g = inputs["gauges"]
    if not g.empty:
        for r in g[g.siaga.notna() & (g.siaga <= 3)].itertuples():
            alerts.append(
                {"id": f"gauge:{r.gauge_id}", "kind": "gauge",
                 "params": {"name": r.gauge_name, "siaga": _int(r.siaga),
                            "level_cm": _num(r.level_cm)},
                 "time": _iso(r.observed_at), "lon": _num(r.lon), "lat": _num(r.lat),
                 "source": "BPBD DKI Jakarta", "severity": 4 - _int(r.siaga)}
            )  # fmt: skip
    rep = inputs["reports_window"]
    if not rep.empty:
        for r in (
            rep.sort_values("observed_at", ascending=False).head(MAX_REPORT_ALERTS).itertuples()
        ):
            alerts.append(
                {"id": f"report:{r.report_id}", "kind": "report",
                 "params": {"depth_cm": _num(r.depth_cm)},
                 "time": _iso(r.observed_at), "lon": _num(r.lon), "lat": _num(r.lat),
                 "source": "PetaBencana.id", "severity": report_severity(r.depth_cm, tiers)}
            )  # fmt: skip
    for r in inputs["warnings"].itertuples():
        c = wkt.loads(r.geometry_wkt).representative_point()
        alerts.append(
            {"id": f"warning:{r.warning_id}", "kind": "warning", "params": {"event": r.event},
             "time": _iso(r.sent_at), "lon": round(c.x, 4), "lat": round(c.y, 4),
             "source": "BMKG", "severity": 1}
        )  # fmt: skip
    alerts.sort(key=lambda a: a["time"] or "", reverse=True)
    alerts.sort(key=lambda a: a["severity"], reverse=True)  # stable: severity, then time
    return alerts


def build_now(con: duckdb.DuckDBPyConnection, settings: Settings) -> Json:
    status = _gold(con, settings, "kelurahan_status")
    sources = _gold(con, settings, "source_status")
    inputs = _inputs(con, settings)
    gfm = sources.set_index("source").loc["gfm", "last_observed_at"]
    shown = status[(status.status > 0) | (status.confidence != 1)]
    rain_max = status.rain_3h_mm.max()
    gauges = inputs["gauges"]
    return {
        "generated_at": _iso(datetime.now(UTC)),
        "run_ts": _iso(settings.run_ts),
        "method_version": settings.method_version,
        "sources": [
            {
                "id": r.source,
                "last_success_at": _iso(r.last_success_at),
                "last_observed_at": _iso(r.last_observed_at),
                "stale": bool(r.is_stale),
            }
            for r in sources.itertuples()
        ],  # fmt: skip
        "kpis": {
            "kelurahan_flagged": int((status.status >= 2).sum()),
            "reports_6h": len(inputs["reports_window"]),
            "rain_3h_max_mm": _num(rain_max),
            "gauge_worst": None if gauges.empty else gauge_worst(gauges),
            "satellite_last_acquired_at": _iso(gfm),
        },
        "kelurahan": {
            r.kelurahan_code: [_int(r.status), _int(r.confidence)] for r in shown.itertuples()
        },
        "alerts": _alerts(inputs, settings.method["depth_tiers_cm"]),
    }


VULN_FIELDS = ("relative_class", "perka_class", "score", "social", "economic", "physical",
               "environmental", "poverty_pct_proxy")  # fmt: skip


def vulnerability_json(mart: pd.DataFrame) -> Json:
    """vulnerability.json: {code: [relative_class, perka_class, score, 4 components, poverty]}."""
    from floodlens.process.vulnerability import load_vulnerability_method

    def cell(x: Any) -> Any:
        v = _num(x)
        return round(v, 3) if isinstance(v, float) else v

    # dbt-duckdb writes an empty external model as one all-null row (no inputs built yet).
    mart = mart[mart["kelurahan_code"].notna()]
    return {
        "method_version": load_vulnerability_method()["method_version"],
        "generated_at": _iso(datetime.now(UTC)),
        "kelurahan": {
            r["kelurahan_code"]: [cell(r[f]) for f in VULN_FIELDS] for r in mart.to_dict("records")
        },
    }


def _point(lon: Any, lat: Any) -> Json | None:
    if _num(lon) is None or _num(lat) is None:
        return None
    return {"type": "Point", "coordinates": [_num(lon), _num(lat)]}


def _fc(features: list[Json]) -> Json:
    return {"type": "FeatureCollection", "features": features}


def satellite_fc(extent: pd.DataFrame | None, run_ts: datetime, max_age_hours: float) -> Json:
    """GFM flood polygons from passes young enough to describe "now" (same age as the banner)."""
    fresh = _window(
        _latest(extent, ["product_id", "geometry_wkt"]),
        "acquired_at",
        run_ts - timedelta(hours=max_age_hours),
        run_ts,
    )
    return _fc(
        [
            {"type": "Feature", "geometry": mapping(wkt.loads(r.geometry_wkt)),
             "properties": {"product_id": r.product_id, "time": _iso(r.acquired_at)}}
            for r in fresh.itertuples()
        ]
    )  # fmt: skip


def write_public(settings: Settings, out_dir: Path = Path("dist/public")) -> list[Path]:
    con = connect(settings)
    now = build_now(con, settings)
    inputs = _inputs(con, settings)
    tiers = settings.method["depth_tiers_cm"]
    reports = _fc(
        [
            {"type": "Feature", "geometry": _point(r.lon, r.lat),
             "properties": {"id": r.report_id, "time": _iso(r.observed_at),
                            "depth_cm": _num(r.depth_cm),
                            "severity": report_severity(r.depth_cm, tiers),
                            "url": r.source_url}}
            for r in inputs["reports_24h"].itertuples()
        ]
    )  # fmt: skip
    gauges = _fc(
        [
            {"type": "Feature", "geometry": _point(r.lon, r.lat),
             "properties": {"id": r.gauge_id, "name": r.gauge_name, "time": _iso(r.observed_at),
                            "level_cm": _num(r.level_cm), "siaga": _num(r.siaga),
                            "severity": 0 if pd.isna(r.siaga) else 4 - _int(r.siaga)}}
            for r in inputs["gauges"].itertuples()
        ]
    )  # fmt: skip
    satellite = satellite_fc(
        read_bronze(con, settings, "gfm_extent"),
        settings.run_ts,
        settings.method["gfm_max_age_hours"],
    )
    from floodlens.publish.timeline import build_places, live_timeline

    files = {"now.json": now, "reports.geojson": reports, "gauges.geojson": gauges,
             "satellite.geojson": satellite, "timeline.json": live_timeline(con, settings),
             "places.json": build_places(con, settings),
             "vulnerability.json": vulnerability_json(
                 _gold(con, settings, "kelurahan_vulnerability"))}  # fmt: skip
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, body in files.items():
        path = out_dir / name
        path.write_text(json.dumps(body, ensure_ascii=False, allow_nan=False), encoding="utf8")
        paths.append(path)
    return paths
