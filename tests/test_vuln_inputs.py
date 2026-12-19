from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from floodlens.process.vuln_inputs import WORLDPOP_BANDS, population_indicators, zonal_sum

NODATA = -99999.0


def _two_kelurahan() -> gpd.GeoDataFrame:
    """West and east halves of a 4 x 4 grid of 0.01-degree cells at (106.80, -6.10)."""
    return gpd.GeoDataFrame(
        {"code": ["31.71.01.1001", "31.71.01.1002"]},
        geometry=[box(106.80, -6.14, 106.82, -6.10), box(106.82, -6.14, 106.84, -6.10)],
        crs="EPSG:4326",
    )


def _raster(path: Path, values: np.ndarray) -> Path:
    profile = {
        "driver": "GTiff", "height": 4, "width": 4, "count": 1, "dtype": "float32",
        "crs": "EPSG:4326", "transform": from_origin(106.80, -6.10, 0.01, 0.01), "nodata": NODATA,
    }  # fmt: skip
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(values.astype("float32"), 1)
    return path


def test_zonal_sum_synthetic(tmp_path: Path) -> None:
    values = np.arange(16, dtype="float32").reshape(4, 4)
    out = zonal_sum(_raster(tmp_path / "r.tif", values), _two_kelurahan())
    assert out.to_dict() == {
        "31.71.01.1001": pytest.approx(values[:, :2].sum()),
        "31.71.01.1002": pytest.approx(values[:, 2:].sum()),
    }


def test_nodata_counts_zero(tmp_path: Path) -> None:
    values = np.ones((4, 4), dtype="float32")
    values[:, 2:] = NODATA
    out = zonal_sum(_raster(tmp_path / "r.tif", values), _two_kelurahan())
    assert out["31.71.01.1001"] == pytest.approx(8)
    assert out["31.71.01.1002"] == 0


def test_population_indicators_columns(tmp_path: Path) -> None:
    raster = _raster(tmp_path / "r.tif", np.ones((4, 4), dtype="float32"))
    out = population_indicators({name: raster for name in WORLDPOP_BANDS}, _two_kelurahan())
    assert list(out.columns) == ["code", "pop", "female", "male", "under5", "over65"]
    row = out.set_index("code").loc["31.71.01.1001"]
    assert (row["female"], row["male"], row["pop"]) == (8, 8, 16)
    assert row["under5"] == 16  # t_00 + t_01
    assert row["over65"] == 48  # t_65 ... t_90
