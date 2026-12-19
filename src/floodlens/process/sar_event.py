"""One validation event's SAR runs (PRD §9.1, §9.4): Otsu change detection, the U-Net and
GFM on every listed pass, scored per kelurahan into bronze `sar_kelurahan` of the event lake
(data/events/<id>). A method whose input is missing is skipped with a log line."""

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

from floodlens.events import PassRef, load_events
from floodlens.ingest.gfm import kelurahan_fractions, masks_for_range, to_grid
from floodlens.lake import append_bronze, connect, read_static_gdf
from floodlens.process.otsu import MaskResult, change_mask
from floodlens.process.sar import cache_db, load_db, read_db, reference_db, scene_for
from floodlens.process.sar_masks import Grid, load_masks, sar_grid
from floodlens.schemas import SarKelurahanSchema
from floodlens.settings import Settings

log = logging.getLogger(__name__)
GFM_MATCH = timedelta(hours=2)


def event_lake(event_id: str) -> str:
    return f"data/events/{event_id}"


def sar_fractions(
    res: MaskResult, grid: Grid, kelurahan: gpd.GeoDataFrame, masks: dict[str, np.ndarray]
) -> pd.DataFrame:
    """Per kelurahan: observed, flooded and cropland-flooded area, its non-built (open) area,
    and the observed share of that open area. Kelurahan the pass never saw get no row."""
    t, crs = grid.transform, grid.crs
    base = kelurahan_fractions(res.flood, res.valid, t, crs, kelurahan)
    crop = kelurahan_fractions(res.cropland_flag, res.valid, t, crs, kelurahan)
    everywhere = np.ones_like(res.valid)
    open_ = kelurahan_fractions(~masks["built"], everywhere, t, crs, kelurahan)
    crop = crop.rename(columns={"flooded_m2": "cropland_flooded_m2"})
    open_ = open_.rename(columns={"flooded_m2": "open_m2"})
    out = base.merge(crop[["kelurahan_code", "cropland_flooded_m2"]], on="kelurahan_code")
    out = out.merge(open_[["kelurahan_code", "open_m2"]], on="kelurahan_code")
    out["observed_share"] = (out.observed_m2 / out.open_m2.where(out.open_m2 > 0)).fillna(0)
    out["flood_fraction"] = out.flooded_m2 / out.observed_m2
    return out


def pass_rows(
    pass_time: datetime,
    results: dict[str, MaskResult],
    grid: Grid,
    kelurahan: gpd.GeoDataFrame,
    masks: dict[str, np.ndarray],
) -> pd.DataFrame:
    parts = [sar_fractions(r, grid, kelurahan, masks).assign(method=m) for m, r in results.items()]
    df = pd.concat(parts, ignore_index=True)
    df["pass_time"] = pd.Timestamp(pass_time).tz_convert("UTC").as_unit("ns")
    for c in ("observed_m2", "flooded_m2", "cropland_flooded_m2", "open_m2"):
        df[c] = df[c].astype(float)
    return df[list(SarKelurahanSchema.columns)]


def apply_masks(flood: np.ndarray, valid: np.ndarray, masks: dict[str, np.ndarray]) -> MaskResult:
    """The same exclusions for every method: built-up and permanent water are not assessed,
    flood needs low ground (HAND)."""
    valid = valid & ~masks["built"] & ~masks["perm_water"]
    flood = flood & valid & masks["hand_ok"]
    return MaskResult(flood, valid, flood & masks["cropland"])


def _stamp(p: PassRef) -> str:
    return f"{p.time:%Y%m%dT%H%M}"


def _cached(path: Path, grid: Grid, read: Callable[[], np.ndarray]) -> np.ndarray:
    if path.exists():
        return load_db(path)
    arr = read()
    cache_db(arr, grid, path)
    return arr


def _otsu(
    p: PassRef, grid: Grid, masks: dict[str, np.ndarray], cfg: dict[str, Any], sar_dir: Path
) -> MaskResult:
    scene = scene_for(p)
    new = _cached(sar_dir / f"{_stamp(p)}_vv.tif", grid, lambda: read_db(scene.hrefs["vv"], grid))
    ref = _cached(
        sar_dir / f"{_stamp(p)}_ref_vv.tif", grid,
        lambda: reference_db(p, grid, int(cfg["reference_max_scenes"])),
    )  # fmt: skip
    return change_mask(new, ref, masks, cfg)


def fine_grid(grid: Grid) -> Grid:
    """The same footprint at half the cell size (10 m for the U-Net, aligned 2x2 to the grid)."""
    t = grid.transform
    return Grid(t * t.scale(0.5), grid.width * 2, grid.height * 2, grid.crs)


def _unet(
    p: PassRef, grid: Grid, masks: dict[str, np.ndarray], cfg: dict[str, Any], model_path: Path
) -> MaskResult | None:
    if not model_path.exists():
        log.warning("no U-Net checkpoint at %s: unet skipped", model_path)
        return None
    from floodlens.ml.unet import load_model, predict

    scene = scene_for(p)
    fine = fine_grid(grid)
    x = np.stack([read_db(scene.hrefs[b], fine) for b in ("vv", "vh")])
    model, norm = load_model(model_path)
    prob = predict(model, norm, x)
    del x
    with np.errstate(all="ignore"):
        coarse = np.nanmean(prob.reshape(grid.height, 2, grid.width, 2), axis=(1, 3))
    valid = np.isfinite(coarse)
    return apply_masks(valid & (np.nan_to_num(coarse) >= cfg["unet_threshold"]), valid, masks)


def _gfm(p: PassRef, grid: Grid, masks: dict[str, np.ndarray]) -> MaskResult | None:
    t = pd.Timestamp(p.time)
    products = masks_for_range(t - GFM_MATCH, t + GFM_MATCH)
    tiles = [tile for _, ts in products for tile in ts]
    if not tiles:
        log.warning("no GFM product for pass %s: gfm skipped", _stamp(p))
        return None
    g = to_grid(tiles, grid)
    return apply_masks(g.flood, g.valid, masks)


def write_mask(res: MaskResult, grid: Grid, path: Path) -> Path:
    """uint8 COG: 0 dry, 1 flood, 255 not assessed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.where(res.valid, res.flood.astype("uint8"), 255).astype("uint8")
    with rasterio.open(
        path, "w", driver="GTiff", height=grid.height, width=grid.width, count=1,
        dtype="uint8", crs=grid.crs, transform=grid.transform, nodata=255, tiled=True,
        compress="deflate",
    ) as dst:  # fmt: skip
        dst.write(arr, 1)
    return path


def run_sar_event(event_id: str, settings: Settings, model_path: Path | None = None) -> int:
    """All three methods on every pass of the event -> bronze sar_kelurahan rows written."""
    from floodlens.ml.unet import MODEL

    event = load_events()[event_id]
    con = connect(settings)
    kelurahan = read_static_gdf(con, settings, "kelurahan")
    grid = sar_grid()
    masks = load_masks(settings)
    kel = kelurahan.to_crs(grid.crs)
    ev_settings = replace(settings, lake_root=event_lake(event_id))
    sar_dir = Path(ev_settings.lake_root) / "sar"
    frames = []
    for p in event.passes:
        results: dict[str, MaskResult] = {"otsu": _otsu(p, grid, masks, settings.method, sar_dir)}
        unet = _unet(p, grid, masks, settings.method, model_path or MODEL)
        if unet is not None:
            results["unet"] = unet
        gfm = _gfm(p, grid, masks)
        if gfm is not None:
            results["gfm"] = gfm
        for method, res in results.items():
            write_mask(res, grid, sar_dir / f"{_stamp(p)}_{method}.tif")
            log.info("%s %s: %d flood px", _stamp(p), method, int(res.flood.sum()))
        frames.append(pass_rows(p.time, results, grid, kel, masks))
    df = SarKelurahanSchema.validate(pd.concat(frames, ignore_index=True), lazy=True)
    append_bronze(connect(ev_settings), ev_settings, "sar_kelurahan", df)
    return len(df)
