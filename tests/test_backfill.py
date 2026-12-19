"""Event replay (M2 Task 12): hour-by-hour dbt over a whole event already in bronze."""

from dataclasses import replace
from datetime import timedelta

import geopandas as gpd
import httpx
import pandas as pd
import respx
from lake_seed import seed_lake

from floodlens import probes
from floodlens.backfill import replay
from floodlens.lake import append_bronze, connect
from floodlens.settings import Settings, load_settings

BEKASI = "32.75.01.1001"


def _status(settings: Settings) -> pd.Series:
    path = f"{settings.lake_root}/gold/kelurahan_status/run_ts={settings.run_ts:%Y%m%dT%H}"
    df = connect(settings).execute(f"select * from read_parquet('{path}/part.parquet')").df()
    return df.set_index("kelurahan_code").status


def test_replay_ignores_future_rows(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    """Review Focus 4: the whole window sits in bronze at once; rows stamped after run_ts must
    not change the status at run_ts."""
    v1 = replace(settings, method=load_settings(settings.run_ts, "v1").method, method_version="v1")
    seed_lake(v1, kelurahan_gdf)
    t = pd.Timestamp(v1.run_ts)
    con = connect(v1)
    report = pd.DataFrame(
        {"report_id": ["future"], "observed_at": [t + timedelta(hours=2)], "lon": [107.005],
         "lat": [-6.235], "depth_cm": pd.array([50], dtype="Int64"),
         "source_url": ["https://petabencana.id/reports/y"]}
    )  # fmt: skip
    rain = pd.DataFrame(
        {"obs_start": [t + timedelta(minutes=30)], "obs_end": [t + timedelta(hours=1)],
         "cell_lon": [107.05], "cell_lat": [-6.25], "rain_mm": [40.0], "provider": ["imerg_early"]}
    )  # fmt: skip
    append_bronze(con, v1, "petabencana_reports", report)
    append_bronze(con, v1, "rain", rain)
    later = replace(v1, run_ts=v1.run_ts + timedelta(hours=2))
    replay(v1, [v1.run_ts, later.run_ts])
    assert _status(v1)[BEKASI] == 0
    assert _status(later)[BEKASI] != 0


def test_imerg_temporal_param() -> None:
    start = pd.Timestamp("2020-01-01T00:00Z").to_pydatetime()
    end = pd.Timestamp("2020-01-02T00:00Z").to_pydatetime()
    with respx.mock() as router:
        route = router.get(url__startswith=probes.CMR_GRANULES).mock(
            return_value=httpx.Response(200, json={"items": []})
        )
        assert probes.search_imerg_early(page_size=10, start=start, end=end) == []
    params = route.calls[0].request.url.params
    assert params["temporal"] == "2020-01-01T00:00:00Z,2020-01-02T00:00:00Z"
