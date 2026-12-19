"""Static mask stack for the SAR flood mask (PRD §9.1 step 3), on one fixed 20 m UTM grid:
HAND below the threshold, permanent water, built-up and cropland."""

import math
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from affine import Affine
from rasterio import features
from rasterio.enums import Resampling
from rasterio.merge import merge
from rasterio.warp import reproject, transform_bounds

from floodlens.config import load_aoi
from floodlens.lake import _copy, connect, read_static_gdf
from floodlens.process.vuln_inputs import WORLDCOVER
from floodlens.settings import Settings

CRS = "EPSG:32748"
MASK_BANDS = ("hand_ok", "perm_water", "built", "cropland")
FABDEM_ZIP = (
    "https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/S10E100-N00E110_FABDEM_V1-2.zip"
)
FABDEM = [
    f"/vsizip//vsicurl/{FABDEM_ZIP}/{t}_FABDEM_V1-2.tif"
    for t in ("S07E106", "S07E107", "S06E106", "S06E107")
]  # the zip serves byte ranges, so only these four AOI tiles are read
JRC = [
    "/vsicurl/https://storage.googleapis.com/global-surface-water/downloads2021/"
    "occurrence/occurrence_100E_0Nv1_4_2021.tif"
]
HAND_PAD_DEG = 0.1  # route flow a little beyond the AOI so edge cells find their channel


@dataclass(frozen=True)
class Grid:
    transform: Affine
    width: int
    height: int
    crs: str = CRS


def sar_grid(aoi: tuple[float, float, float, float] | None = None, res: float = 20.0) -> Grid:
    """The AOI in UTM 48S, bounds snapped outward to whole `res` cells."""
    x0, y0, x1, y1 = transform_bounds("EPSG:4326", CRS, *(aoi or load_aoi()))
    x0, y0 = math.floor(x0 / res) * res, math.floor(y0 / res) * res
    x1, y1 = math.ceil(x1 / res) * res, math.ceil(y1 / res) * res
    return Grid(Affine(res, 0, x0, 0, -res, y1), round((x1 - x0) / res), round((y1 - y0) / res))


def hand(dem: np.ndarray, transform: Affine, stream_cells: int) -> np.ndarray:
    """Height above nearest drainage (m); channels start at `stream_cells` upstream cells."""
    from pysheds.grid import Grid as FlowGrid
    from pysheds.sview import Raster, ViewFinder

    if not hasattr(np, "in1d"):  # pysheds 0.5 still calls np.in1d (removed in numpy 2.4)
        np.in1d = np.isin  # type: ignore[attr-defined]
    nodata = ~np.isfinite(dem)
    view = ViewFinder(affine=transform, shape=dem.shape, nodata=np.float64(-9999))
    raw = Raster(np.where(nodata, -9999, dem).astype("float64"), viewfinder=view)
    flow = FlowGrid(viewfinder=view)
    routed = flow.resolve_flats(flow.fill_depressions(flow.fill_pits(raw)))
    fdir = flow.flowdir(routed)
    acc = flow.accumulation(fdir)
    out = np.asarray(flow.compute_hand(fdir, routed, acc >= stream_cells), dtype="float32")
    out[nodata | (out < -1000)] = np.nan
    return out


def _onto(sources: list[str | Path], grid: Grid, how: Resampling, fill: float) -> np.ndarray:
    """Warp each source onto the grid; later sources fill only cells still empty."""
    out = np.full((grid.height, grid.width), np.nan, "float32")
    for path in sources:
        with rasterio.open(path) as src:
            part = np.full_like(out, np.nan)
            reproject(
                rasterio.band(src, 1), part, dst_transform=grid.transform, dst_crs=grid.crs,
                dst_nodata=np.nan, resampling=how,
            )  # fmt: skip
        out = np.where(np.isnan(out), part, out)
    return np.where(np.isnan(out), fill, out)


def _hand_on_grid(dem: list[str | Path], grid: Grid, stream_cells: int) -> np.ndarray:
    x0, y0, x1, y1 = transform_bounds(grid.crs, "EPSG:4326", *_bounds(grid))
    bounds = (x0 - HAND_PAD_DEG, y0 - HAND_PAD_DEG, x1 + HAND_PAD_DEG, y1 + HAND_PAD_DEG)
    srcs = [rasterio.open(p) for p in dem]
    try:
        mosaic, transform = merge(srcs, bounds=bounds, nodata=np.nan, dtype="float32")
        crs = srcs[0].crs
    finally:
        for s in srcs:
            s.close()
    h = hand(mosaic[0], transform, stream_cells)
    out = np.full((grid.height, grid.width), np.nan, "float32")
    reproject(
        h, out, src_transform=transform, src_crs=crs, src_nodata=np.nan,
        dst_transform=grid.transform, dst_crs=grid.crs, dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )  # fmt: skip
    return out


def _bounds(grid: Grid) -> tuple[float, float, float, float]:
    t = grid.transform
    return t.c, t.f + t.e * grid.height, t.c + t.a * grid.width, t.f


def masks_path(settings: Settings) -> Path:
    return Path(f"{settings.lake_root}/static/sar_masks.tif")


def build_sar_masks(
    settings: Settings,
    dem: list[str | Path] | None = None,
    jrc: list[str | Path] | None = None,
    worldcover: list[str | Path] | None = None,
    grid: Grid | None = None,
) -> Path:
    """Write the 4-band uint8 mask stack (MASK_BANDS) to {lake_root}/static/sar_masks.tif."""
    g = grid or sar_grid()
    m = settings.method
    h = _hand_on_grid(list(dem or FABDEM), g, int(m["hand_stream_cells"]))
    occurrence = _onto(list(jrc or JRC), g, Resampling.nearest, 0)
    cover = _onto(list(worldcover or WORLDCOVER), g, Resampling.mode, 0)
    bands = {
        "hand_ok": np.isfinite(h) & (h <= m["hand_max_m"]),
        "perm_water": (occurrence >= m["perm_water_occurrence_min"]) & (occurrence <= 100),
        "built": cover == 50,
        "cropland": cover == 40,
    }
    out = masks_path(settings)
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        out, "w", driver="GTiff", height=g.height, width=g.width, count=len(MASK_BANDS),
        dtype="uint8", crs=g.crs, transform=g.transform, tiled=True, compress="deflate",
    ) as dst:  # fmt: skip
        for i, name in enumerate(MASK_BANDS, start=1):
            dst.write(bands[name].astype("uint8"), i)
            dst.set_band_description(i, name)
    return out


def load_masks(settings: Settings) -> dict[str, np.ndarray]:
    with rasterio.open(masks_path(settings)) as src:
        return {name: src.read(i).astype(bool) for i, name in enumerate(MASK_BANDS, start=1)}


def hand_by_kelurahan(h: np.ndarray, grid: Grid, kelurahan: gpd.GeoDataFrame) -> pd.DataFrame:
    """Median HAND (m, 1 dp) of each kelurahan's pixels; NaN pixels are left out."""
    kel = kelurahan.to_crs(grid.crs)
    index = features.rasterize(
        ((g, i + 1) for i, g in enumerate(kel.geometry)),
        out_shape=h.shape, transform=grid.transform, fill=0, dtype="int32",
    )  # fmt: skip
    keep = (index > 0) & np.isfinite(h)
    px = pd.DataFrame({"i": index[keep], "h": h[keep]})
    med = px.groupby("i").h.median().round(1)
    codes = kel["code"].to_numpy()
    return pd.DataFrame(
        {"kelurahan_code": codes[med.index.to_numpy() - 1], "hand_m": med.to_numpy("float64")}
    )


def kelurahan_hand(settings: Settings) -> pd.DataFrame:
    """HAND per kelurahan for the map popover, written to {lake_root}/static/kelurahan_hand.parquet.
    Recomputed from FABDEM (the mask stack keeps only HAND <= threshold, not metres)."""
    g = sar_grid()
    h = _hand_on_grid(list(FABDEM), g, int(settings.method["hand_stream_cells"]))
    con = connect(settings)
    df = hand_by_kelurahan(h, g, read_static_gdf(con, settings, "kelurahan"))
    _copy(con, df, f"{settings.lake_root}/static/kelurahan_hand.parquet")
    return df
