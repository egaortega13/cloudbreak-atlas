"""dbt build on a tiny fixture lake (method v0)."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import geopandas as gpd
import pandas as pd
import pytest
from lake_seed import seed_lake

from floodlens.lake import connect
from floodlens.process.transform import DBT_DIR, run_dbt
from floodlens.settings import Settings


def _gold(settings: Settings, mart: str) -> pd.DataFrame:
    con = connect(settings)
    path = f"{settings.lake_root}/gold/{mart}/run_ts={settings.run_ts:%Y%m%dT%H}/part.parquet"
    return con.execute(f"select * from read_parquet('{path}')").df()


def _ran_unit_tests() -> bool:
    target = Path(os.environ.get("DBT_TARGET_PATH") or DBT_DIR / "target")
    results = json.loads((target / "run_results.json").read_text(encoding="utf8"))["results"]
    return any(r["unique_id"].startswith("unit_test.") for r in results)


def test_dbt_build_on_fixture_lake(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    seed_lake(settings, kelurahan_gdf)
    run_dbt(settings, unit_tests=True)
    assert _ran_unit_tests()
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
    # Pipeline runs skip unit tests: in the Airflow container the clock can step back, and dbt
    # then leaves a unit test unresolved (created_at < started_at) and crashes the build.
    assert not _ran_unit_tests()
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


class _FlakyRunner:
    """dbtRunner stand-in: fails `fails` times, then succeeds."""

    calls = 0

    def __init__(self, fails: int) -> None:
        self.fails = fails

    def __call__(self) -> "_FlakyRunner":
        return self

    def invoke(self, args: list[str]) -> SimpleNamespace:
        _FlakyRunner.calls += 1
        return SimpleNamespace(success=_FlakyRunner.calls > self.fails, exception=None)


def test_dbt_retries_a_failed_build(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """The Airflow container's clock steps back (WSL2): a step during dbt's parse leaves nodes
    unresolved and that one build fails. The next build is clean."""
    import floodlens.process.transform as transform

    _FlakyRunner.calls = 0
    monkeypatch.setattr(transform, "dbtRunner", _FlakyRunner(fails=1))
    run_dbt(settings)
    assert _FlakyRunner.calls == 2

    _FlakyRunner.calls = 0
    monkeypatch.setattr(transform, "dbtRunner", _FlakyRunner(fails=99))
    with pytest.raises(RuntimeError):
        run_dbt(settings)
    assert _FlakyRunner.calls == 3
