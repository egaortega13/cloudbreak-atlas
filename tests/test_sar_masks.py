from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

pytest.importorskip("pysheds")

from floodlens.process.sar_masks import Grid, build_sar_masks, hand, sar_grid  # noqa: E402
from floodlens.settings import load_settings  # noqa: E402


def test_sar_grid_snapped() -> None:
    g = sar_grid()
    assert g.transform.a == 20 and g.crs == "EPSG:32748"
    assert g.transform.c % 20 == 0 and g.transform.f % 20 == 0
    assert 5_500 <= g.width <= 5_700 and 5_500 <= g.height <= 5_700


def _valley() -> np.ndarray:
    rows, cols = np.mgrid[0:50, 0:50]
    return (np.abs(rows - 25) * 1.0 + cols * 0.01 + 10).astype("float32")


def test_hand_valley() -> None:
    h = hand(_valley(), from_origin(700_000, 9_300_000, 30, 30), stream_cells=200)
    assert np.nanmax(np.abs(h[25, 5:45])) < 0.01
    assert h[20, 10] == pytest.approx(5, abs=0.5)


def test_hand_nodata_nan() -> None:
    dem = _valley()
    dem[0:3, 0:3] = np.nan
    h = hand(dem, from_origin(700_000, 9_300_000, 30, 30), stream_cells=200)
    assert np.isnan(h[0:3, 0:3]).all()


def _tif(path: Path, arr: np.ndarray, transform, crs: str, nodata=None) -> Path:  # type: ignore[no-untyped-def]
    with rasterio.open(
        path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
        dtype=arr.dtype, crs=crs, transform=transform, nodata=nodata,
    ) as dst:  # fmt: skip
        dst.write(arr, 1)
    return path


def test_build_sar_masks_bands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLOODLENS_LAKE", str(tmp_path / "lake"))
    # 1.5 km x 1.5 km UTM 48S box; sources in EPSG:4326 cover it.
    grid = Grid(from_origin(700_000, 9_300_000, 20, 20), 75, 75)
    geo = from_origin(106.79, -6.31, 0.0003, 0.0003)  # ~33 m cells, 200x200
    dem = _tif(tmp_path / "dem.tif", _valley().repeat(4, 0).repeat(4, 1), geo, "EPSG:4326")
    jrc = np.full((200, 200), 95, "uint8")
    jrc[:, 100:] = 10
    wc = np.full((200, 200), 50, "uint8")
    wc[100:, :] = 40
    out = build_sar_masks(
        load_settings(method_version="v1"),
        dem=[dem],
        jrc=[_tif(tmp_path / "jrc.tif", jrc, geo, "EPSG:4326")],
        worldcover=[_tif(tmp_path / "wc.tif", wc, geo, "EPSG:4326")],
        grid=grid,
    )
    with rasterio.open(out) as src:
        assert src.count == 4 and src.dtypes[0] == "uint8"
        assert src.descriptions == ("hand_ok", "perm_water", "built", "cropland")
        b = src.read()
    assert b[1].any() and not b[1].all()
    assert b[2].any() and b[3].any() and not (b[2] & b[3]).any()
