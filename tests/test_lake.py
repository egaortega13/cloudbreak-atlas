from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from floodlens.lake import append_bronze, connect, read_bronze, write_bronze, write_run
from floodlens.settings import Settings, load_settings


def test_write_bronze_is_idempotent(settings: Settings) -> None:
    con = connect(settings)
    df = pd.DataFrame({"a": [1, 2]})
    write_bronze(con, settings, "x", df)
    path = write_bronze(con, settings, "x", df)
    assert path.endswith("bronze/x/run_ts=20260123T05/part.parquet")
    glob = f"{settings.lake_root}/bronze/x/**/*.parquet"
    n = con.execute(f"select count(*) from read_parquet('{glob}')").fetchone()
    assert n == (2,)


def test_run_ts_is_floored_utc() -> None:
    local = datetime(2026, 1, 23, 12, 47, tzinfo=ZoneInfo("Asia/Jakarta"))
    assert load_settings(local).run_ts == datetime(2026, 1, 23, 5, tzinfo=UTC)


def test_write_run_records_failure(settings: Settings) -> None:
    con = connect(settings)
    write_run(con, settings, "petabencana_reports", "failed", 0, "boom")
    row = con.execute(
        f"select status, error, rows from read_parquet("
        f"'{settings.lake_root}/bronze/_runs/**/*.parquet', hive_partitioning = true)"
    ).fetchone()
    assert row == ("failed", "boom", 0)


def test_settings_loads_method_v0(settings: Settings) -> None:
    assert settings.method_version == "v0"
    assert settings.method["rain_3h_watch_mm"] == 30


def test_write_after_empty_read_bronze(settings: Settings) -> None:
    """read_bronze must not leave an open result that blocks the next write (DuckDB 2.0)."""
    con = connect(settings)
    assert read_bronze(con, settings, "absent") is None
    write_bronze(con, settings, "absent", pd.DataFrame({"a": [1]}))


def test_append_bronze_keeps_rows_of_the_same_hour(settings: Settings) -> None:
    con = connect(settings)
    append_bronze(con, settings, "t", pd.DataFrame({"a": [1]}))
    append_bronze(con, settings, "t", pd.DataFrame({"a": [2]}))
    df = read_bronze(con, settings, "t")
    assert df is not None and sorted(df.a) == [1, 2]


def test_read_static_gdf_through_duckdb(settings: Settings) -> None:
    """Static layers are read via DuckDB so an r2:// lake works (geopandas cannot open r2://)."""
    import geopandas as gpd
    from shapely.geometry import box

    from floodlens.lake import read_static_gdf

    path = f"{settings.lake_root}/static/kelurahan.parquet"
    Path(path).parent.mkdir(parents=True)
    gpd.GeoDataFrame(
        {"code": ["A"]}, geometry=[box(106, -6.2, 106.1, -6.1)], crs="EPSG:4326"
    ).to_parquet(path)
    gdf = read_static_gdf(connect(settings), settings, "kelurahan")
    assert gdf.crs.to_epsg() == 4326
    assert gdf.code.tolist() == ["A"]
    assert gdf.geometry.iloc[0].bounds == (106, -6.2, 106.1, -6.1)
