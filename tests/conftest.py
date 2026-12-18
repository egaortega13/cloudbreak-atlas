from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import box

from floodlens.settings import Settings, load_settings

RUN_TS = datetime(2026, 1, 23, 5, tzinfo=UTC)


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("FLOODLENS_LAKE", str(tmp_path / "lake"))
    for key in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"):
        monkeypatch.delenv(key, raising=False)
    return load_settings(RUN_TS)


def make_kelurahan_gdf() -> gpd.GeoDataFrame:
    """Three 0.01-degree squares inside the AOI, in different 0.1-degree rain cells."""
    rows = [
        ("31.71.01.1001", "Gambir", "Gambir", "Kota Adm. Jakarta Pusat", 106.815, -6.175),
        ("31.71.01.1002", "Cideng", "Gambir", "Kota Adm. Jakarta Pusat", 106.905, -6.275),
        ("32.75.01.1001", "Bekasi Jaya", "Bekasi Timur", "Kota Bekasi", 107.005, -6.235),
    ]
    return gpd.GeoDataFrame(
        {
            "code": [r[0] for r in rows],
            "bps_code": ["", "", ""],
            "name": [r[1] for r in rows],
            "kecamatan": [r[2] for r in rows],
            "kabkota": [r[3] for r in rows],
            "area_m2": [1.2e6] * 3,
            "centroid_lon": [r[4] for r in rows],
            "centroid_lat": [r[5] for r in rows],
        },
        geometry=[box(r[4] - 0.005, r[5] - 0.005, r[4] + 0.005, r[5] + 0.005) for r in rows],
        crs="EPSG:4326",
    )


@pytest.fixture
def kelurahan_gdf() -> gpd.GeoDataFrame:
    return make_kelurahan_gdf()


@pytest.fixture(scope="module")
def kelurahan_module() -> gpd.GeoDataFrame:
    return make_kelurahan_gdf()
