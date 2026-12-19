"""Kelurahan HAND and the static event timelines (M3 Task 2)."""

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from affine import Affine
from lake_seed import seed_lake
from shapely.geometry import box

from floodlens.events import load_events
from floodlens.process.sar_masks import Grid, hand_by_kelurahan
from floodlens.publish.events import EVENTS_DIR, publish_events
from floodlens.settings import Settings

MAX_BYTES = 5 * 1024 * 1024


def test_kelurahan_hand_median() -> None:
    grid = Grid(Affine(1, 0, 0, 0, -1, 4), 4, 4, "EPSG:32748")
    h = np.array(
        [[1, 2, 10, 11], [2, 3, 10, 11], [2, np.nan, 10, 11], [5, 2, 10, 11]], dtype="float32"
    )
    kel = gpd.GeoDataFrame(
        {"code": ["left", "right"]}, geometry=[box(0, 0, 2, 4), box(2, 0, 4, 4)], crs="EPSG:32748"
    )
    df = hand_by_kelurahan(h, grid, kel).set_index("kelurahan_code")
    assert df.hand_m.to_dict() == {"left": 2.0, "right": 10.5}


def test_event_file_window(
    settings: Settings,
    kelurahan_gdf: gpd.GeoDataFrame,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ev = load_events()["2025-03"]
    lake = tmp_path / "events" / "2025-03"
    monkeypatch.setattr(
        "floodlens.publish.events.event_lake", lambda eid: str(tmp_path / "events" / eid)
    )
    seed_lake(replace(settings, lake_root=str(lake), run_ts=ev.window_end), kelurahan_gdf)
    out = tmp_path / "out"
    publish_events(out, ["2025-03"])
    tl = json.loads((out / "2025-03.json").read_text(encoding="utf8"))
    # the replay runs window_start .. window_end - 1 h (backfill.replay hours)
    assert tl["hours"] == (ev.window_end - ev.window_start) // timedelta(hours=1)
    assert tl["event"] == {
        "id": "2025-03",
        "name": ev.name,
        "window_start": "2025-03-02T17:00:00Z",
        "window_end": "2025-03-05T17:00:00Z",
    }
    assert tl["method_version"] == "v1"
    index = json.loads((out / "index.json").read_text(encoding="utf8"))
    assert index[0]["id"] == "2025-03" and index[0]["passes"] == ["2025-03-03T22:25:00Z"]


def test_event_index_lists_four() -> None:
    index = json.loads((EVENTS_DIR / "index.json").read_text(encoding="utf8"))
    assert [e["id"] for e in index] == list(load_events())


def test_event_files_under_5mb() -> None:
    files = sorted(EVENTS_DIR.glob("*.json"))
    assert len(files) == 5
    assert all(f.stat().st_size < MAX_BYTES for f in files)
