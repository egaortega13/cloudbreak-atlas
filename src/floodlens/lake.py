"""DuckDB access to the lake: bronze partitions and ingest run records."""

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import duckdb
import geopandas as gpd
import pandas as pd

from floodlens.settings import Settings


def connect(settings: Settings) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.install_extension("spatial")
    con.load_extension("spatial")
    con.install_extension("httpfs")
    con.load_extension("httpfs")
    keys = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")
    if all(os.environ.get(k) for k in keys):
        account, key_id, secret = (os.environ[k] for k in keys)
        con.execute(
            "CREATE OR REPLACE SECRET r2 (TYPE r2, KEY_ID ?, SECRET ?, ACCOUNT_ID ?)",
            [key_id, secret, account],
        )
    return con


def _partition(settings: Settings) -> str:
    return f"run_ts={settings.run_ts:%Y%m%dT%H}"


def _copy(con: duckdb.DuckDBPyConnection, df: pd.DataFrame, path: str) -> str:
    if "://" not in path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con.register("_df", df)
    try:
        con.execute(f"COPY (SELECT * FROM _df) TO '{path}' (FORMAT parquet)")
    finally:
        con.unregister("_df")
    return path


def write_bronze(
    con: duckdb.DuckDBPyConnection, settings: Settings, table: str, df: pd.DataFrame
) -> str:
    """Write (overwrite) this run's bronze partition for a table; re-runs are idempotent."""
    path = f"{settings.lake_root}/bronze/{table}/{_partition(settings)}/part.parquet"
    return _copy(con, df, path)


def append_bronze(
    con: duckdb.DuckDBPyConnection, settings: Settings, table: str, df: pd.DataFrame
) -> str:
    """Add rows to this run's bronze partition (incremental sources: a same-hour retry that
    finds more data must not drop what the first attempt wrote)."""
    path = f"{settings.lake_root}/bronze/{table}/{_partition(settings)}/part.parquet"
    # glob a wildcard: on s3/r2 a literal path is returned unchecked, even when absent
    if con.execute(f"select count(*) from glob('{path[:-8]}*.parquet')").fetchall() != [(0,)]:
        df = pd.concat([con.execute(f"select * from read_parquet('{path}')").df(), df])
    return _copy(con, df.reset_index(drop=True), path)


def write_run(
    con: duckdb.DuckDBPyConnection,
    settings: Settings,
    source: str,
    status: Literal["ok", "failed"],
    rows: int,
    error: str | None,
) -> None:
    record = pd.DataFrame(
        {
            "status": [status],
            "rows": [rows],
            "error": [error],
            "run_at": [settings.run_ts],
            "finished_at": [datetime.now(UTC)],
        }
    )
    path = f"{settings.lake_root}/bronze/_runs/source={source}/{_partition(settings)}/part.parquet"
    _copy(con, record, path)


def write_quarantine(
    con: duckdb.DuckDBPyConnection, settings: Settings, source: str, error: str, raw: str | None
) -> str:
    """Keep what a failed ingest saw, for inspection; it is never published."""
    path = f"{settings.lake_root}/quarantine/{source}/{_partition(settings)}/part.parquet"
    return _copy(con, pd.DataFrame({"error": [error], "raw": [raw]}), path)


def read_bronze(
    con: duckdb.DuckDBPyConnection, settings: Settings, table: str
) -> pd.DataFrame | None:
    """All partitions of a bronze table (with hive column run_ts), or None if absent."""
    glob = f"{settings.lake_root}/bronze/{table}/**/*.parquet"
    if con.execute(f"select count(*) from glob('{glob}')").fetchall() == [(0,)]:
        return None
    sql = f"select * from read_parquet('{glob}', hive_partitioning = true, union_by_name = true)"
    return con.execute(sql).df()


def read_static_gdf(
    con: duckdb.DuckDBPyConnection, settings: Settings, name: str
) -> gpd.GeoDataFrame:
    """A static GeoParquet layer (EPSG:4326) via DuckDB, so local and r2:// lakes both work."""
    path = f"{settings.lake_root}/static/{name}.parquet"
    df = con.execute(
        f"select * exclude (geometry), ST_AsWKB(geometry) as wkb from read_parquet('{path}')"
    ).df()
    geometry = gpd.GeoSeries.from_wkb(df.pop("wkb").map(bytes), crs="EPSG:4326")
    return gpd.GeoDataFrame(df, geometry=geometry)
