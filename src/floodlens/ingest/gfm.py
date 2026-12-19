"""Copernicus GFM flood extent -> flooded share of each kelurahan, plus extent polygons.

API facts (verified live 2026-12-19, see docs/m0/sources.md): POST /auth/login gives a
bearer token and the user id (`client_id`); GET /aoi/{aoi}/products lists Sentinel-1 products
(`product_time` in UTC without offset); GET /download/product/{product}/{user} returns a public
link to a zip of EPSG:4326 GeoTIFFs at ~20 m. ENSEMBLE_FLOOD: 0 dry, 1 flood, 255 no data.
ENSEMBLE_EXCLAYER: 1 where the ensemble cannot classify (e.g. radar shadow, dense urban).
"""

import io
import os
import zipfile
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import duckdb
import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
from affine import Affine
from rasterio import features
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.io import MemoryFile
from rasterio.warp import reproject
from rasterio.windows import Window, from_bounds
from shapely.geometry import box, shape

from floodlens.config import load_aoi
from floodlens.lake import append_bronze, read_bronze, read_static_gdf
from floodlens.schemas import GfmExtentSchema, GfmKelurahanSchema
from floodlens.settings import Settings

if TYPE_CHECKING:
    from floodlens.process.otsu import MaskResult
    from floodlens.process.sar_masks import Grid

API = "https://api.gfm.eodc.eu/v2"
# AOI "Cloudbreak Atlas Jabodetabek" (= config aoi_bbox), created 2026-12-19
# in the project GFM account.
AOI_ID = "1f0650bbb3b2d63f02b307adca745888e68aa61dd588a6af5f7ad60b533176fd"
LOOKBACK = timedelta(days=8)  # matches stg_gfm_kelurahan's window
EARTH_RADIUS_M = 6371008.8
SIMPLIFY_DEG = 0.0002
TIMEOUT = 120.0


def _pixel_area_m2(transform: Affine, crs: str, rows: int) -> np.ndarray:
    """Area of one pixel per row (m2): constant if projected, cos(lat)-scaled if geographic."""
    if not CRS.from_user_input(crs).is_geographic:
        return np.full(rows, abs(transform.a * transform.e))
    lat = transform.f + transform.e * (np.arange(rows) + 0.5)
    deg = EARTH_RADIUS_M * np.pi / 180
    return abs(transform.a * transform.e) * deg * deg * np.cos(np.radians(lat))


def kelurahan_fractions(
    flood: np.ndarray, valid: np.ndarray, transform: Affine, crs: str, kelurahan: gpd.GeoDataFrame
) -> pd.DataFrame:
    """Flooded and observed area per kelurahan; kelurahan never observed get no row."""
    kel = kelurahan.to_crs(crs)
    index = features.rasterize(
        ((g, i + 1) for i, g in enumerate(kel.geometry)),
        out_shape=flood.shape, transform=transform, fill=0, dtype="int32",
    )  # fmt: skip
    area = np.broadcast_to(_pixel_area_m2(transform, crs, flood.shape[0])[:, None], flood.shape)
    n = len(kel) + 1
    observed = np.bincount(index.ravel(), weights=(area * valid).ravel(), minlength=n)[1:]
    flooded = np.bincount(index.ravel(), weights=(area * (flood & valid)).ravel(), minlength=n)[1:]
    out = pd.DataFrame(
        {"kelurahan_code": kel["code"].to_numpy(), "flooded_m2": flooded, "observed_m2": observed}
    )
    return out[out.observed_m2 > 0].reset_index(drop=True)


def polygonize(flood: np.ndarray, transform: Affine, crs: str) -> gpd.GeoDataFrame:
    """Flood pixels as simplified EPSG:4326 polygons."""
    geoms = [
        shape(g) for g, _ in features.shapes(flood.astype("uint8"), mask=flood, transform=transform)
    ]
    out = gpd.GeoDataFrame(geometry=geoms, crs=crs).to_crs(4326)
    out["geometry"] = out.simplify(SIMPLIFY_DEG)
    return out[~out.is_empty].reset_index(drop=True)


Tile = tuple[np.ndarray, np.ndarray, Affine, str]


def read_product(zf: zipfile.ZipFile, bounds: tuple[float, float, float, float]) -> list[Tile]:
    """Flood and valid (observed, not excluded) masks over the AOI, one per Equi7 tile in the
    zip that overlaps it. A scene zip holds every 300 km tile the scene touches."""
    tiles = []
    for name in sorted(n for n in zf.namelist() if "_ENSEMBLE_FLOOD_" in n and n.endswith(".tif")):
        tile = name.split("_ENSEMBLE_")[0]
        with MemoryFile(zf.read(name)) as mf, mf.open() as src:
            b = src.bounds
            if (
                b.right <= bounds[0]
                or b.left >= bounds[2]
                or b.top <= bounds[1]
                or b.bottom >= bounds[3]
            ):
                continue
            win = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
            win = win.intersection(Window(0, 0, src.width, src.height))
            flood_raw = src.read(1, window=win)
            transform, crs = src.window_transform(win), src.crs.to_string()
        excl = next(
            n
            for n in zf.namelist()
            if n.startswith(f"{tile}_ENSEMBLE_EXCLAYER_") and n.endswith(".tif")
        )
        with MemoryFile(zf.read(excl)) as mf, mf.open() as src:
            excluded = src.read(1, window=win) == 1
        valid = (flood_raw != 255) & ~excluded
        tiles.append(((flood_raw == 1) & valid, valid, transform, crs))
    return tiles


def _login(client: httpx.Client) -> tuple[dict[str, str], str]:
    r = client.post(
        f"{API}/auth/login",
        json={"email": os.environ["GFM_USER"], "password": os.environ["GFM_PASS"]},
    )
    r.raise_for_status()
    body = r.json()
    return {"Authorization": f"bearer {body['access_token']}"}, body["client_id"]


def _since(con: duckdb.DuckDBPyConnection, settings: Settings) -> pd.Timestamp:
    floor = pd.Timestamp(settings.run_ts) - LOOKBACK
    done = read_bronze(con, settings, "gfm_kelurahan")
    if done is None or done.empty:
        return floor
    return max(floor, pd.Timestamp(done["acquired_at"].max()))


def _products(
    client: httpx.Client, headers: dict[str, str], since: pd.Timestamp, until: pd.Timestamp
) -> list[dict[str, Any]]:
    fmt = "%Y-%m-%dT%H:%M:%S"
    r = client.get(
        f"{API}/aoi/{AOI_ID}/products",
        headers=headers,
        params={"time": "range", "from": since.strftime(fmt), "to": until.strftime(fmt)},
    )
    r.raise_for_status()
    products: list[dict[str, Any]] = r.json()["products"]
    return [p for p in products if pd.Timestamp(p["product_time"], tz="UTC") > since]


def masks_for_range(
    start: pd.Timestamp,
    end: pd.Timestamp,
    bounds: tuple[float, float, float, float] | None = None,
) -> list[tuple[dict[str, Any], list[Tile]]]:
    """Flood/valid tiles over the AOI for every GFM product after `start` up to `end`."""
    bounds = bounds or load_aoi()
    out = []
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        headers, _ = _login(client)
        for p in _products(client, headers, start, end):
            # Per scene, not per product: the product download holds only one of its tiles.
            link = client.get(
                f"{API}/download/scene-product/{p['cell_code']}/{AOI_ID}", headers=headers
            )
            link.raise_for_status()
            blob = client.get(link.json()["download_link"])
            blob.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(blob.content)) as zf:
                out.append((p, read_product(zf, bounds)))
    return out


def to_grid(tiles: list[Tile], grid: "Grid") -> "MaskResult":
    """GFM flood/valid tiles warped (nearest) onto a SAR grid; GFM has no cropland flag."""
    from floodlens.process.otsu import MaskResult

    flood = np.zeros((grid.height, grid.width), bool)
    valid = np.zeros_like(flood)
    for f, v, transform, crs in tiles:
        for src, dst in ((f & v, flood), (v, valid)):
            part = np.zeros(dst.shape, "uint8")
            reproject(
                src.astype("uint8"), part, src_transform=transform, src_crs=crs,
                dst_transform=grid.transform, dst_crs=grid.crs, resampling=Resampling.nearest,
            )  # fmt: skip
            dst |= part.astype(bool)
    return MaskResult(flood & valid, valid, np.zeros_like(flood))


def ingest(settings: Settings, con: duckdb.DuckDBPyConnection) -> int:
    """New GFM products since the last ingested one -> bronze gfm_kelurahan and gfm_extent."""
    bounds = load_aoi()
    kelurahan = read_static_gdf(con, settings, "kelurahan")
    kelurahan = kelurahan[kelurahan.intersects(box(*bounds))]
    fractions, extents = [], []
    for p, tiles in masks_for_range(_since(con, settings), pd.Timestamp(settings.run_ts), bounds):
        meta = {
            "product_id": p["product_id"],
            "acquired_at": pd.Timestamp(p["product_time"], tz="UTC"),
        }
        if not tiles:
            continue
        per_tile = [kelurahan_fractions(*t, kelurahan) for t in tiles]
        frac = pd.concat(per_tile).groupby("kelurahan_code", as_index=False).sum()
        fractions.append(frac.assign(**meta))
        for flood, _valid, transform, crs in tiles:
            shapes = polygonize(flood, transform, crs)
            extents.append(pd.DataFrame({**meta, "geometry_wkt": shapes.geometry.to_wkt()}))
    if not fractions:
        return 0  # nothing new: keep this hour's partition (a same-hour retry must not wipe it)
    frac_df = pd.concat(fractions)
    frac_df = frac_df.assign(flood_fraction=frac_df.flooded_m2 / frac_df.observed_m2)
    frac_df = GfmKelurahanSchema.validate(_typed(frac_df.reset_index(drop=True)), lazy=True)
    ext_df = GfmExtentSchema.validate(_typed(pd.concat(extents).reset_index(drop=True)), lazy=True)
    append_bronze(con, settings, "gfm_kelurahan", frac_df)
    append_bronze(con, settings, "gfm_extent", ext_df)
    return len(frac_df)


def _typed(df: pd.DataFrame) -> pd.DataFrame:
    """Give the columns the schema's dtypes (pandas infers object/ns variants)."""
    out = df.copy()
    out["acquired_at"] = pd.to_datetime(out["acquired_at"], utc=True).astype("datetime64[ns, UTC]")
    for c in ("observed_m2", "flooded_m2", "flood_fraction"):
        if c in out:
            out[c] = out[c].astype(float)
    for c in ("product_id", "kelurahan_code", "geometry_wkt"):
        if c in out:
            out[c] = out[c].astype(str)
    return out
