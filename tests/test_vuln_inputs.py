from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import Point, box

from floodlens.process.vuln_inputs import (
    WORLDPOP_BANDS,
    build_vulnerability_inputs,
    building_indicators,
    facility_counts,
    landcover_ha,
    population_indicators,
    zonal_sum,
)
from floodlens.process.vulnerability import load_vulnerability_method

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


def _points(xy: list[tuple[float, float]], **cols: list) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(cols, geometry=[Point(x, y) for x, y in xy], crs="EPSG:4326")


def test_small_share() -> None:
    west = [(106.805, -6.105), (106.806, -6.106), (106.807, -6.107)]
    buildings = _points(west, id=["a", "b", "c"], area_m2=[20.0, 30.0, 200.0])
    out = building_indicators(buildings, _two_kelurahan(), small_m2=40).set_index("code")
    assert list(out.columns) == ["n_buildings", "footprint_m2", "small_share"]
    assert out.loc["31.71.01.1001", "n_buildings"] == 3
    assert out.loc["31.71.01.1001", "footprint_m2"] == pytest.approx(250.0)
    assert out.loc["31.71.01.1001", "small_share"] == pytest.approx(2 / 3)


def test_kelurahan_without_buildings_is_zero() -> None:
    buildings = _points([(106.805, -6.105)], id=["a"], area_m2=[20.0])
    out = building_indicators(buildings, _two_kelurahan(), small_m2=40).set_index("code")
    assert out.loc["31.71.01.1002"].tolist() == [0, 0.0, 0.0]


def test_facility_counts_by_category() -> None:
    places = _points(
        [(106.805, -6.105), (106.806, -6.106), (106.825, -6.105), (106.826, -6.106)],
        id=list("abcd"),
        category=["school", "hospital", "school", "restaurant"],
    )
    cats = {"public": ["school"], "critical": ["hospital"]}
    out = facility_counts(places, _two_kelurahan(), cats).set_index("code")
    assert out.loc["31.71.01.1001"].tolist() == [1, 1]
    assert out.loc["31.71.01.1002"].tolist() == [1, 0]


def test_overture_fixture_counts(kelurahan_gdf: gpd.GeoDataFrame) -> None:
    fixtures = Path(__file__).parent / "fixtures" / "overture"
    kel = kelurahan_gdf
    b = building_indicators(gpd.read_parquet(fixtures / "buildings.parquet"), kel, small_m2=40)
    assert b.set_index("code").loc["31.71.01.1001", "n_buildings"] == 200
    assert b["small_share"].between(0, 1).all()
    cats = load_vulnerability_method()["facility_categories"]
    f = facility_counts(gpd.read_parquet(fixtures / "places.parquet"), kel, cats)
    assert list(f.columns) == ["code", "public", "critical"]


def _uint8_raster(path: Path, values: np.ndarray, west: float, north: float, res: float) -> Path:
    h, w = values.shape
    profile = {
        "driver": "GTiff", "height": h, "width": w, "count": 1, "dtype": "uint8",
        "crs": "EPSG:4326", "transform": from_origin(west, north, res, res), "nodata": 0,
    }  # fmt: skip
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(values.astype("uint8"), 1)
    return path


def test_landcover_ha_synthetic(tmp_path: Path) -> None:
    grid = np.full((4, 4), 50)  # built everywhere
    grid[:, 0] = 40  # west column cropland
    grid[0, 3] = 95  # one mangrove cell in the east
    tif = _uint8_raster(tmp_path / "wc.tif", grid, 106.80, -6.10, 0.01)
    out = landcover_ha([tif], _two_kelurahan()).set_index("code")
    assert list(out.columns) == [
        "cropland_ha", "built_ha", "forest_ha", "shrub_ha", "wetland_ha", "mangrove_ha",
    ]  # fmt: skip
    cell_ha = out.loc["31.71.01.1001", "cropland_ha"] / 4
    assert cell_ha == pytest.approx(0.01 * 111_320 * 0.01 * 110_574 / 1e4, rel=0.01)
    assert out.loc["31.71.01.1001", "built_ha"] == pytest.approx(4 * cell_ha)
    assert out.loc["31.71.01.1002", "built_ha"] == pytest.approx(7 * cell_ha)
    assert out.loc["31.71.01.1002", "mangrove_ha"] == pytest.approx(cell_ha)
    assert out.loc["31.71.01.1002", "forest_ha"] == 0


def test_build_inputs_one_row_per_kelurahan(
    tmp_path: Path, kelurahan_gdf: gpd.GeoDataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    from floodlens.settings import load_settings

    monkeypatch.setenv("FLOODLENS_LAKE", str(tmp_path))
    static = tmp_path / "static"
    (static / "worldpop").mkdir(parents=True)
    kel = kelurahan_gdf.assign(kabkota=["Kota Jakarta Pusat", "Kota Jakarta Pusat", "Kota Bekasi"])
    kel.to_parquet(static / "kelurahan.parquet")
    for band in WORLDPOP_BANDS:
        _uint8_raster(static / "worldpop" / f"{band}.tif", np.ones((40, 40)), 106.80, -6.10, 0.01)
    fixtures = Path(__file__).parent / "fixtures" / "overture"
    for name in ("buildings", "places"):
        (static / f"overture_{name}.parquet").write_bytes(
            (fixtures / f"{name}.parquet").read_bytes()
        )
    wc = _uint8_raster(tmp_path / "wc.tif", np.full((40, 40), 40), 106.80, -6.10, 0.01)

    out = pd.read_parquet(build_vulnerability_inputs(load_settings(), worldcover=[wc]))
    assert len(out) == 3 and out["code"].is_unique
    assert out.set_index("code").loc["32.75.01.1001", "poverty_pct"] == pytest.approx(3.96)
    assert out["pop"].gt(0).all() and out["cropland_ha"].gt(0).all()
