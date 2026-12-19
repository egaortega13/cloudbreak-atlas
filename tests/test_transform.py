"""dbt build on a tiny fixture lake (method v0)."""

import geopandas as gpd
import pandas as pd
from lake_seed import seed_lake

from floodlens.lake import connect
from floodlens.process.transform import run_dbt
from floodlens.settings import Settings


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


def test_dbt_target_follows_lake(settings: Settings) -> None:
    from dataclasses import replace

    from floodlens.process.transform import dbt_target

    assert dbt_target(settings) == "lake"
    assert dbt_target(replace(settings, lake_root="r2://floodlens-lake")) == "r2"
