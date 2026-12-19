from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from floodlens.events import PassRef
from floodlens.process import sar
from floodlens.process.sar import cache_db, find_scenes, load_db, read_db, scene_for
from floodlens.process.sar_masks import Grid


def _frame(path: Path, x0: float, value: float, nodata: float | None = None) -> str:
    arr = np.full((40, 40), value, "float32")
    with rasterio.open(
        path, "w", driver="GTiff", height=40, width=40, count=1, dtype="float32",
        crs="EPSG:32748", transform=from_origin(x0, 9_300_400, 10, 10), nodata=nodata,
    ) as dst:  # fmt: skip
        dst.write(arr, 1)
    return str(path)


GRID = Grid(from_origin(700_000, 9_300_400, 20, 20), 40, 20)  # 800 m x 400 m


def test_read_db_mosaics_frames(tmp_path: Path) -> None:
    a = _frame(tmp_path / "a.tif", 700_000, 0.01)  # -20 dB, x 700000-700400
    b = _frame(tmp_path / "b.tif", 700_200, 0.1)  # -10 dB, x 700200-700600
    db = read_db([a, b], GRID, sign=lambda h: h)
    assert db[:, 12] == pytest.approx(-20)  # overlap: first frame wins
    assert db[:, 25] == pytest.approx(-10)  # b only
    assert np.isnan(db[:, 35]).all()  # neither frame


def test_read_db_zero_is_nan(tmp_path: Path) -> None:
    a = _frame(tmp_path / "a.tif", 700_000, 0.0)
    assert np.isnan(read_db([a], GRID, sign=lambda h: h)[:, :20]).all()


def test_cache_roundtrip(tmp_path: Path) -> None:
    arr = np.array([[-17.234, np.nan]], "float32")
    grid = Grid(from_origin(700_000, 9_300_000, 20, 20), 2, 1)
    out = load_db(cache_db(arr, grid, tmp_path / "x.tif"))
    assert out[0, 0] == pytest.approx(-17.23) and np.isnan(out[0, 1])


def _item(minute: int, href: str) -> dict[str, Any]:
    return {
        "id": f"S1A_{minute}",
        "datetime": datetime(2020, 1, 2, 11, minute, tzinfo=UTC),
        "relative_orbit": 98,
        "orbit_state": "ascending",
        "vv_href": href + "vv",
        "vh_href": href + "vh",
    }


def test_find_scenes_groups_frames(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sar.probes, "search_s1_rtc", lambda *a, **k: [_item(15, "a"), _item(16, "b")]
    )
    scenes = find_scenes((106.3, -6.9, 107.3, -5.9), "2020-01-02", "2020-01-03")
    assert len(scenes) == 1 and scenes[0].hrefs["vv"] == ["avv", "bvv"]


def test_scene_for_missing_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sar.probes, "search_s1_rtc", lambda *a, **k: [])
    p = PassRef(datetime(2020, 1, 2, 11, 15, tzinfo=UTC), "ascending", 98)
    with pytest.raises(LookupError, match="2020-01-02"):
        scene_for(p)


def test_read_db_retries_a_failed_frame(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A truncated HTTP tile read must not end a run of many minutes: the frame is signed
    and read again."""
    from floodlens.process import sar

    monkeypatch.setattr(sar, "RETRY_WAIT_S", 0)
    a = _frame(tmp_path / "a.tif", 700_000, 0.01)
    calls: list[str] = []

    def flaky_sign(href: str) -> str:
        calls.append(href)
        return str(tmp_path / "missing.tif") if len(calls) == 1 else href

    db = read_db([a], GRID, sign=flaky_sign)
    assert db[:, 12] == pytest.approx(-20)
    assert len(calls) == 2
