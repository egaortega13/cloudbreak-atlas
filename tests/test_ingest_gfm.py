import json
import zipfile
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
import pytest
import respx
from rasterio.transform import from_origin
from shapely.geometry import box

from floodlens.ingest import gfm
from floodlens.lake import connect, read_bronze
from floodlens.settings import Settings

FIX = Path("tests/fixtures/gfm")
API = "https://api.gfm.eodc.eu/v2"
# 0.0001 deg pixels at the equator: 11.1195 m on a side.
PIX_M2 = (0.0001 * 6371008.8 * np.pi / 180) ** 2


def _two_halves() -> gpd.GeoDataFrame:
    """Two kelurahan splitting a 10 x 10 px raster at lon 0.0005."""
    return gpd.GeoDataFrame(
        {"code": ["A", "B"]},
        geometry=[box(0, -0.001, 0.0005, 0), box(0.0005, -0.001, 0.001, 0)],
        crs="EPSG:4326",
    )


def test_fraction_synthetic() -> None:
    flood = np.zeros((10, 10), bool)
    flood[:, :2] = True  # 20 px, all in A
    valid = np.ones((10, 10), bool)
    out = gfm.kelurahan_fractions(
        flood, valid, from_origin(0, 0, 0.0001, 0.0001), "EPSG:4326", _two_halves()
    )
    out = out.set_index("kelurahan_code")
    assert out.loc["A", "flooded_m2"] == pytest.approx(20 * PIX_M2, rel=1e-6)
    assert out.loc["A", "observed_m2"] == pytest.approx(50 * PIX_M2, rel=1e-6)
    assert out.loc["B", "flooded_m2"] == 0


def test_excluded_pixels_not_observed() -> None:
    flood = np.zeros((10, 10), bool)
    valid = np.ones((10, 10), bool)
    valid[:, 5:] = False  # B fully excluded or no data
    out = gfm.kelurahan_fractions(
        flood, valid, from_origin(0, 0, 0.0001, 0.0001), "EPSG:4326", _two_halves()
    )
    assert out["kelurahan_code"].tolist() == ["A"]  # never-observed kelurahan get no row


def test_fixture_roundtrip() -> None:
    with zipfile.ZipFile(FIX / "product_crop.zip") as zf:
        [(flood, valid, transform, crs)] = gfm.read_product(zf, (106.3, -6.9, 107.3, -5.9))
    assert flood.shape == (200, 200)
    assert int(flood.sum()) == 598
    assert not (flood & ~valid).any()
    assert int(valid.sum()) < 200 * 200 - 17949  # no-data and excluded pixels are not observed
    west, north = transform.c, transform.f
    whole = gpd.GeoDataFrame(
        {"code": ["X"]}, geometry=[box(west, north - 0.05, west + 0.05, north)], crs=crs
    )
    frac = gfm.kelurahan_fractions(flood, valid, transform, crs, whole)
    shapes = gfm.polygonize(flood, transform, crs)
    assert shapes.crs.to_epsg() == 4326
    flooded_from_shapes = shapes.to_crs(6933).area.sum()  # equal-area projection
    assert flooded_from_shapes == pytest.approx(frac["flooded_m2"].iloc[0], rel=0.15)


def _two_tile_zip(tmp_path: Path) -> zipfile.ZipFile:
    """The fixture tile plus a copy renamed as a second Equi7 tile (one per tile in a scene)."""
    path = tmp_path / "scene.zip"
    with zipfile.ZipFile(FIX / "product_crop.zip") as src, zipfile.ZipFile(path, "w") as dst:
        for n in src.namelist():
            dst.writestr(n, src.read(n))
            dst.writestr(n.replace("E042N090T3", "E042N087T3"), src.read(n))
    return zipfile.ZipFile(path)


def test_read_product_reads_every_tile(tmp_path: Path) -> None:
    with _two_tile_zip(tmp_path) as zf:
        assert len(gfm.read_product(zf, (106.3, -6.9, 107.3, -5.9))) == 2
        assert gfm.read_product(zf, (106.3, -6.9, 106.5, -6.7)) == []  # tiles outside the AOI


def _mock_api(router: respx.Router) -> None:
    router.post(f"{API}/auth/login").mock(
        return_value=httpx.Response(200, json={"access_token": "t", "client_id": "u"})
    )
    router.get(url__regex=rf"{API}/aoi/.+/products").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "products.json").read_text("utf8")))
    )
    router.get(url__regex=rf"{API}/download/scene-product/S1D_.+/.+").mock(
        return_value=httpx.Response(
            200, json={"download_link": "https://owncloud.example/s/x/download"}
        )
    )
    router.get("https://owncloud.example/s/x/download").mock(
        return_value=httpx.Response(200, content=(FIX / "product_crop.zip").read_bytes())
    )


def test_ingest_writes_bronze(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GFM_USER", "x")
    monkeypatch.setenv("GFM_PASS", "y")
    Path(f"{settings.lake_root}/static").mkdir(parents=True)
    west, north = 106.99884886557817, -5.908910846918408
    gpd.GeoDataFrame(
        {"code": ["32.16.01.2001"]},
        geometry=[box(west, north - 0.02, west + 0.02, north)],
        crs="EPSG:4326",
    ).to_parquet(f"{settings.lake_root}/static/kelurahan.parquet")
    con = connect(settings)
    with respx.mock(assert_all_called=False) as router:
        _mock_api(router)
        rows = gfm.ingest(replace(settings, run_ts=datetime(2026, 12, 16, tzinfo=UTC)), con)
    assert rows == 2  # one kelurahan row per product (both frames served the same crop)
    df = read_bronze(con, settings, "gfm_kelurahan")
    assert df is not None
    assert set(df.columns) >= {
        "product_id",
        "kelurahan_code",
        "acquired_at",
        "flood_fraction",
        "flooded_m2",
    }
    assert str(df["acquired_at"].dt.tz) == "UTC"
    assert df["flood_fraction"].between(0, 1).all()
    assert read_bronze(con, settings, "gfm_extent") is not None


def test_rerun_in_same_hour_keeps_rows(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing new must not overwrite this hour's partition (a retry would wipe the pass)."""
    monkeypatch.setenv("GFM_USER", "x")
    monkeypatch.setenv("GFM_PASS", "y")
    Path(f"{settings.lake_root}/static").mkdir(parents=True)
    west, north = 106.99884886557817, -5.908910846918408
    gpd.GeoDataFrame(
        {"code": ["32.16.01.2001"]},
        geometry=[box(west, north - 0.02, west + 0.02, north)],
        crs="EPSG:4326",
    ).to_parquet(f"{settings.lake_root}/static/kelurahan.parquet")
    run = replace(settings, run_ts=datetime(2026, 12, 16, tzinfo=UTC))
    con = connect(settings)
    with respx.mock(assert_all_called=False) as router:
        _mock_api(router)
        assert gfm.ingest(run, con) == 2
        assert gfm.ingest(run, con) == 0
    df = read_bronze(con, settings, "gfm_kelurahan")
    assert df is not None and len(df) == 2


def test_to_grid_reprojects_fixture() -> None:
    from rasterio.transform import from_origin

    from floodlens.process.sar_masks import Grid

    with zipfile.ZipFile(FIX / "product_crop.zip") as zf:
        tiles = gfm.read_product(zf, (106.3, -6.9, 107.3, -5.9))
    flood, _valid, transform, crs = tiles[0]
    # a 20 m UTM grid over the fixture's footprint
    from rasterio.warp import transform_bounds

    half = transform.a * 100  # the fixture's north-west quarter
    w, _s, _e, n = transform_bounds(
        crs, "EPSG:32748", transform.c, transform.f - half, transform.c + half, transform.f
    )
    grid = Grid(from_origin(round(w, -1), round(n, -1), 20, 20), 200, 200)
    res = gfm.to_grid(tiles, grid)
    assert res.flood.shape == (200, 200) and res.flood.dtype == bool
    assert res.flood.sum() > 0 and not (res.flood & ~res.valid).any()
    assert not res.cropland_flag.any()


@respx.mock
def test_masks_for_range_yields_products(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GFM_USER", "x")
    monkeypatch.setenv("GFM_PASS", "y")
    _mock_api(respx.mock)
    out = gfm.masks_for_range(
        pd.Timestamp("2026-12-01", tz="UTC"), pd.Timestamp("2026-12-31", tz="UTC")
    )
    assert out and all(len(tiles) >= 1 for _, tiles in out)
    assert all("product_id" in p for p, _ in out)
