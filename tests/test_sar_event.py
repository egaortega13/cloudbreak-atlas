from datetime import UTC, datetime

import geopandas as gpd
import numpy as np
import pytest
from rasterio.transform import from_origin
from shapely.geometry import box

from floodlens.process.otsu import MaskResult
from floodlens.process.sar_event import pass_rows, sar_fractions
from floodlens.process.sar_masks import Grid
from floodlens.schemas import SarKelurahanSchema

GRID = Grid(from_origin(700_000, 9_300_000, 20, 20), 100, 50)  # 2 km x 1 km
PASS = datetime(2025, 3, 3, 22, 25, tzinfo=UTC)


def _kel() -> gpd.GeoDataFrame:
    # A: x 700000-700800 (cols 0-39); B: x 701200-702000 (cols 60-99)
    return gpd.GeoDataFrame(
        {"code": ["A", "B"]},
        geometry=[box(700_000, 9_299_000, 700_800, 9_300_000),
                  box(701_200, 9_299_000, 702_000, 9_300_000)],
        crs="EPSG:32748",
    )  # fmt: skip


def _masks() -> dict[str, np.ndarray]:
    z = np.zeros((GRID.height, GRID.width), bool)
    return {"hand_ok": ~z, "perm_water": z.copy(), "built": z.copy(), "cropland": z.copy()}


def test_unobserved_kelurahan_unscored() -> None:
    valid = np.zeros((50, 100), bool)
    valid[:, :20] = True  # half of A observed, none of B
    flood = valid.copy()
    res = MaskResult(flood, valid, np.zeros_like(flood))
    df = sar_fractions(res, GRID, _kel(), _masks()).set_index("kelurahan_code")
    assert list(df.index) == ["A"]
    assert df.loc["A", "observed_share"] == pytest.approx(0.5)
    assert df.loc["A", "flood_fraction"] == pytest.approx(1.0)


def test_fractions_exclude_built() -> None:
    m = _masks()
    m["built"][:, :20] = True  # half of A is built-up
    valid = ~m["built"]
    flood = np.zeros_like(valid)
    flood[:, 20:30] = True
    res = MaskResult(flood & valid, valid, np.zeros_like(flood))
    df = sar_fractions(res, GRID, _kel(), m).set_index("kelurahan_code")
    a = df.loc["A"]
    assert a.open_m2 == pytest.approx(20 * 50 * 400)  # only the non-built half
    assert a.observed_m2 == pytest.approx(20 * 50 * 400) and a.observed_share == pytest.approx(1)
    assert a.flooded_m2 == pytest.approx(10 * 50 * 400) and a.flood_fraction == pytest.approx(0.5)


def test_methods_tagged() -> None:
    valid = np.ones((50, 100), bool)
    flood = np.zeros_like(valid)
    flood[:, :10] = True
    crop = flood.copy()
    results = {
        "otsu": MaskResult(flood, valid, crop),
        "unet": MaskResult(flood, valid, np.zeros_like(flood)),
        "gfm": MaskResult(np.zeros_like(flood), valid, np.zeros_like(flood)),
    }
    df = SarKelurahanSchema.validate(pass_rows(PASS, results, GRID, _kel(), _masks()))
    assert sorted(df.method.unique()) == ["gfm", "otsu", "unet"] and len(df) == 6
    otsu_a = df[(df.method == "otsu") & (df.kelurahan_code == "A")].iloc[0]
    assert otsu_a.cropland_flooded_m2 == pytest.approx(10 * 50 * 400)
    assert (df.pass_time == PASS).all()
