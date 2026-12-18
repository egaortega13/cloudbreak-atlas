"""dbt build on a tiny fixture lake (method v0)."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import geopandas as gpd
import pandas as pd

from floodlens.ingest import bmkg
from floodlens.lake import connect, write_bronze, write_run
from floodlens.process.transform import run_dbt
from floodlens.settings import Settings

SOURCES = ("rain", "bmkg_cap", "petabencana_reports", "bpbd_gauges", "gfm")


def _utc(ts: pd.Timestamp | object) -> pd.Timestamp:
    return pd.Timestamp(ts).tz_convert("UTC")


def _rain(settings: Settings, mm_gambir: float) -> pd.DataFrame:
    """Six half-hours per cell, newest ending 5 h before run_ts (IMERG latency)."""
    newest = pd.Timestamp(settings.run_ts) - timedelta(hours=5)
    rows = []
    for k in range(6):
        end = newest - timedelta(minutes=30 * k)
        for lon, lat, mm in (
            (106.85, -6.15, mm_gambir),
            (106.95, -6.25, 0.0),
            (107.05, -6.25, 0.0),
        ):
            rows.append(
                {"obs_start": end - timedelta(minutes=30), "obs_end": end, "cell_lon": lon,
                 "cell_lat": lat, "rain_mm": mm, "provider": "imerg_early"}
            )  # fmt: skip
    return pd.DataFrame(rows)


def _report(settings: Settings) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "report_id": ["1"],
            "observed_at": [pd.Timestamp(settings.run_ts) - timedelta(hours=1)],
            "lon": [106.905],
            "lat": [-6.275],
            "depth_cm": pd.array([40], dtype="Int64"),
            "source_url": ["https://petabencana.id/reports/x"],
        }
    )


def _gauge(settings: Settings) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "gauge_id": ["pa-karet"],
            "gauge_name": ["PA. Karet"],
            "observed_at": [pd.Timestamp(settings.run_ts)],
            "lon": [106.81],
            "lat": [-6.198],
            "level_cm": pd.array([320], dtype="Int64"),
            "siaga": pd.array([4], dtype="Int64"),
        }
    )


def seed_lake(
    settings: Settings, gdf: gpd.GeoDataFrame, *, rain: bool = True, failed: tuple[str, ...] = ()
) -> None:
    static = Path(settings.lake_root) / "static"
    static.mkdir(parents=True, exist_ok=True)
    gdf.to_parquet(static / "kelurahan.parquet")
    con = connect(settings)
    if rain:
        write_bronze(con, settings, "rain", _rain(settings, 7.5))
    write_bronze(con, settings, "petabencana_reports", _report(settings))
    earlier = replace(settings, run_ts=settings.run_ts - timedelta(hours=1))
    write_bronze(con, earlier, "petabencana_reports", _report(settings))  # same report again
    write_bronze(con, settings, "bpbd_gauges", _gauge(settings))
    write_bronze(con, settings, "bmkg_warnings", bmkg._empty())
    for s in SOURCES:
        if s in failed:
            write_run(con, settings, s, "failed", 0, "boom")
        else:
            write_run(con, settings, s, "ok", 0 if s == "bmkg_cap" else 1, None)


def _gold(settings: Settings, mart: str) -> pd.DataFrame:
    con = connect(settings)
    path = f"{settings.lake_root}/gold/{mart}/run_ts={settings.run_ts:%Y%m%dT%H}/part.parquet"
    return con.execute(f"select * from read_parquet('{path}')").df()


def test_dbt_build_on_fixture_lake(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    seed_lake(settings, kelurahan_gdf)
    run_dbt(settings)
    st = _gold(settings, "kelurahan_status").set_index("kelurahan_code")
    assert st.loc["31.71.01.1001", "status"] == 1
    assert st.loc["31.71.01.1001", "rain_3h_mm"] == 45.0
    assert st.loc["31.71.01.1002", "status"] == 2
    assert st.loc["31.71.01.1002", "report_count_6h"] == 1  # Review Focus 5
    assert st.loc["32.75.01.1001", "status"] == 0
    assert set(st.method_version) == {"v0"}


def test_failed_run_marks_stale(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    seed_lake(settings, kelurahan_gdf, failed=("petabencana_reports",))
    run_dbt(settings)
    src = _gold(settings, "source_status").set_index("source")
    assert bool(src.loc["petabencana_reports", "is_stale"])
    assert not bool(src.loc["bmkg_cap", "is_stale"])  # ok run with 0 rows (Review Focus 2)
    assert not bool(src.loc["rain", "is_stale"])


def test_no_rain_table_means_low_confidence(
    settings: Settings, kelurahan_gdf: gpd.GeoDataFrame
) -> None:
    seed_lake(settings, kelurahan_gdf, rain=False)
    run_dbt(settings)
    st = _gold(settings, "kelurahan_status").set_index("kelurahan_code")
    assert st.loc["32.75.01.1001", "status"] == 0
    assert st.loc["32.75.01.1001", "confidence"] == 0  # Review Focus 4
