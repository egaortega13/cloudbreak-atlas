"""7-day timeline.json and places.json (M3 Task 1)."""

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import geopandas as gpd
import pandas as pd
from lake_seed import seed_lake

from floodlens.lake import connect, write_bronze
from floodlens.process.transform import run_dbt
from floodlens.publish.now import write_public
from floodlens.publish.timeline import HOURS, build_places, build_timeline
from floodlens.settings import Settings


def _two_runs(settings: Settings, gdf: gpd.GeoDataFrame) -> None:
    """Gold for run_ts and run_ts - 2 h; run_ts - 1 h never ran."""
    seed_lake(settings, gdf)
    run_dbt(replace(settings, run_ts=settings.run_ts - timedelta(hours=2)))
    run_dbt(settings)


def test_timeline_missing_hour_is_null(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    _two_runs(settings, kelurahan_gdf)
    tl = build_timeline(
        connect(settings), settings, settings.run_ts - timedelta(hours=2), settings.run_ts
    )
    assert tl["hours"] == 3
    assert tl["start"] == (settings.run_ts - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert tl["status"][1] is None and tl["reports6h"][1] is None
    assert isinstance(tl["status"][0], dict) and isinstance(tl["status"][2], dict)


def test_timeline_status_matches_gold(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    _two_runs(settings, kelurahan_gdf)
    tl = build_timeline(
        connect(settings), settings, settings.run_ts - timedelta(hours=2), settings.run_ts
    )
    last = tl["status"][2]
    assert last["31.71.01.1002"][0] == 2
    assert all(v != [0, 1] for v in last.values())
    assert tl["reports6h"][2] == {"31.71.01.1002": 1}


def test_timeline_rain_null_when_missing(
    settings: Settings, kelurahan_gdf: gpd.GeoDataFrame
) -> None:
    seed_lake(settings, kelurahan_gdf)
    h = pd.Timestamp(settings.run_ts) - timedelta(hours=3)
    extra = pd.DataFrame(
        {"obs_start": [h - timedelta(hours=1), h - timedelta(minutes=30)],
         "obs_end": [h - timedelta(minutes=30), h],
         "cell_lon": [107.15, 107.15], "cell_lat": [-6.35, -6.35],
         "rain_mm": [4.0, 1.0], "provider": ["imerg_early"] * 2}
    )  # fmt: skip
    write_bronze(
        connect(settings),
        replace(settings, run_ts=settings.run_ts - timedelta(hours=1)),
        "rain",
        extra,
    )
    start = settings.run_ts - timedelta(hours=7)
    tl = build_timeline(connect(settings), settings, start, settings.run_ts)
    cells = tl["rain"]["cells"]
    mm10 = tl["rain"]["mm10"]
    assert mm10[4][cells.index("107.15,-6.35")] == 50  # hour ending run_ts - 3 h
    assert mm10[2][cells.index("106.85,-6.15")] == 150  # two 7.5 mm half-hours ending run_ts - 5 h
    assert mm10[7][cells.index("106.85,-6.15")] is None  # IMERG not arrived for run_ts
    assert len(mm10) == tl["hours"] == 8


def test_timeline_gauges_keep_nulls(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    seed_lake(settings, kelurahan_gdf)
    earlier = replace(settings, run_ts=settings.run_ts - timedelta(hours=1))
    gap = pd.DataFrame(
        {"gauge_id": ["pa-karet"], "gauge_name": ["PA. Karet"],
         "observed_at": [pd.Timestamp(earlier.run_ts)], "lon": [106.81], "lat": [-6.198],
         "level_cm": pd.array([None], dtype="Int64"), "siaga": pd.array([None], dtype="Int64")}
    )  # fmt: skip
    write_bronze(connect(settings), earlier, "bpbd_gauges", gap)
    tl = build_timeline(
        connect(settings), settings, settings.run_ts - timedelta(hours=2), settings.run_ts
    )
    (g,) = tl["gauges"]
    assert g["id"] == "pa-karet" and g["name"] == "PA. Karet"
    assert [r[1:] for r in g["readings"]] == [[None, None], [320, 4]]
    assert g["readings"] == sorted(g["readings"], key=lambda r: r[0])


def test_timeline_has_no_personal_fields(
    settings: Settings, kelurahan_gdf: gpd.GeoDataFrame
) -> None:
    seed_lake(settings, kelurahan_gdf)
    tl = build_timeline(
        connect(settings), settings, settings.run_ts - timedelta(hours=2), settings.run_ts
    )
    assert len(tl["reports"]) == 1  # the same report from two ingests counts once
    assert set(tl["reports"][0]) == {"id", "time", "lon", "lat", "depth_cm", "url"}
    assert tl["reports"][0]["id"] == "1"
    assert tl["depth_tiers_cm"] == [30, 70]  # report severity tiers, from the method config
    assert tl["passes"] == []


def test_places_rows(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    seed_lake(settings, kelurahan_gdf)
    places = build_places(connect(settings), settings)["kelurahan"]
    assert places["31.71.01.1001"][:3] == ["Gambir", "Gambir", "Kota Adm. Jakarta Pusat"]
    assert places["31.71.01.1001"][3:5] == [106.815, -6.175]
    assert places["31.71.01.1001"][5] is None


def test_places_hand_from_static(settings: Settings, kelurahan_gdf: gpd.GeoDataFrame) -> None:
    seed_lake(settings, kelurahan_gdf)
    pd.DataFrame({"kelurahan_code": ["31.71.01.1001"], "hand_m": [2.5]}).to_parquet(
        Path(settings.lake_root) / "static" / "kelurahan_hand.parquet"
    )
    places = build_places(connect(settings), settings)["kelurahan"]
    assert places["31.71.01.1001"][5] == 2.5
    assert places["31.71.01.1002"][5] is None


def test_write_public_writes_timeline(
    settings: Settings, kelurahan_gdf: gpd.GeoDataFrame, tmp_path: Path
) -> None:
    seed_lake(settings, kelurahan_gdf)
    run_dbt(settings)
    write_public(settings, tmp_path / "public")
    tl = json.loads((tmp_path / "public" / "timeline.json").read_text(encoding="utf8"))
    assert tl["hours"] == HOURS == 168
    assert tl["status"][-1] is not None and tl["status"][0] is None
    assert "kelurahan" in json.loads(
        (tmp_path / "public" / "places.json").read_text(encoding="utf8")
    )


def test_timeline_merges_frames_of_one_pass(
    settings: Settings, kelurahan_gdf: gpd.GeoDataFrame
) -> None:
    """GFM stamps each scene frame of a pass ~25 s apart: one pass, one tick."""
    seed_lake(settings, kelurahan_gdf)
    t = pd.Timestamp(settings.run_ts) - timedelta(hours=3)
    gfm = pd.DataFrame(
        {"product_id": ["a", "b"], "kelurahan_code": ["31.71.01.1001"] * 2,
         "acquired_at": [t, t + timedelta(seconds=25)], "flood_fraction": [0.0, 0.0],
         "flooded_m2": [0.0, 0.0], "observed_m2": [1.0, 1.0]}
    )  # fmt: skip
    write_bronze(connect(settings), settings, "gfm_kelurahan", gfm)
    tl = build_timeline(
        connect(settings), settings, settings.run_ts - timedelta(hours=5), settings.run_ts
    )
    assert tl["passes"] == [t.strftime("%Y-%m-%dT%H:%M:%SZ")]
