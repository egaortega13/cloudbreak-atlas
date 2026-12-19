"""Sentinel-1 RTC passes: find them on Planetary Computer and read AOI windows onto a Grid."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.errors import RasterioIOError
from rasterio.vrt import WarpedVRT

from floodlens import probes
from floodlens.config import load_aoi
from floodlens.events import PassRef, reference_season
from floodlens.process.sar_masks import Grid

FRAME_GAP = timedelta(minutes=10)  # frames of one pass are ~1 min apart; passes are days apart
MATCH = timedelta(minutes=30)
CACHE_NODATA = -32768
# A COG read over HTTP can come back truncated; a pass reads dozens of frames.
RETRIES = 3
RETRY_WAIT_S = 15

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Scene:
    time: datetime
    orbit_state: str
    relative_orbit: int
    hrefs: dict[str, list[str]]  # band ("vv", "vh") -> frame COG hrefs, in time order


def find_scenes(
    aoi: tuple[float, float, float, float],
    start: str,
    end: str,
    relative_orbit: int | None = None,
) -> list[Scene]:
    """RTC items over the AOI, frames of one pass grouped into one Scene."""
    items = sorted(probes.search_s1_rtc(aoi, start, end), key=lambda i: i["datetime"])
    if relative_orbit is not None:
        items = [i for i in items if i["relative_orbit"] == relative_orbit]
    groups: list[list[dict]] = []  # type: ignore[type-arg]
    for it in items:
        last = groups[-1][-1] if groups else None
        if (
            last
            and it["relative_orbit"] == last["relative_orbit"]
            and it["datetime"] - last["datetime"] < FRAME_GAP
        ):
            groups[-1].append(it)
        else:
            groups.append([it])
    return [
        Scene(
            time=g[0]["datetime"],
            orbit_state=g[0]["orbit_state"],
            relative_orbit=g[0]["relative_orbit"],
            hrefs={b: [i[f"{b}_href"] for i in g if i.get(f"{b}_href")] for b in ("vv", "vh")},
        )
        for g in groups
    ]


def scene_for(p: PassRef) -> Scene:
    """The scene of a listed pass (within 30 min), or LookupError naming it."""
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    scenes = find_scenes(
        load_aoi(), (p.time - MATCH).strftime(fmt), (p.time + MATCH).strftime(fmt),
        p.relative_orbit,
    )  # fmt: skip
    if not scenes:
        raise LookupError(f"no Sentinel-1 RTC scene for pass {p.time:%Y-%m-%dT%H:%M}Z")
    return scenes[0]


def _sign(href: str) -> str:
    import planetary_computer

    return str(planetary_computer.sign(href))


def read_db(hrefs: list[str], grid: Grid, sign: Callable[[str], str] = _sign) -> np.ndarray:
    """Backscatter in dB on the grid; frames mosaicked first-valid; NaN where no data or <= 0."""
    out = np.full((grid.height, grid.width), np.nan, "float32")
    for href in hrefs:
        for attempt in range(RETRIES):
            try:
                lin = _read_frame(sign(href), grid)
                break
            except RasterioIOError:
                if attempt == RETRIES - 1:
                    raise
                log.warning("read failed, retrying %s", href.split("?")[0])
                time.sleep(RETRY_WAIT_S)
        with np.errstate(divide="ignore", invalid="ignore"):
            db = np.where(lin > 0, 10 * np.log10(lin), np.nan).astype("float32")
        out = np.where(np.isnan(out), db, out)
    return out


def _read_frame(url: str, grid: Grid) -> np.ndarray:
    """One frame's linear backscatter warped onto the grid."""
    with rasterio.open(url) as probe:
        res, factors = abs(probe.transform.a), probe.overviews(1)
    # Coarsest overview still at least as fine as the grid: 4x fewer bytes at 20 m.
    level = max((i for i, f in enumerate(factors) if res * f <= grid.transform.a), default=-1)
    opts = {"overview_level": level} if level >= 0 else {}
    with rasterio.open(url, **opts) as src, WarpedVRT(
        src, crs=grid.crs, transform=grid.transform, width=grid.width, height=grid.height,
        src_nodata=src.nodata if src.nodata is not None else 0, nodata=np.nan,
        resampling=Resampling.average, dtype="float32",
    ) as vrt:  # fmt: skip
        lin: np.ndarray = vrt.read(1)
    return lin


def reference_db(p: PassRef, grid: Grid, max_scenes: int, band: str = "vv") -> np.ndarray:
    """Median dB of up to `max_scenes` dry-season acquisitions of the same track."""
    start, end = reference_season(p)
    scenes = find_scenes(load_aoi(), start.isoformat(), end.isoformat(), p.relative_orbit)
    if not scenes:
        raise LookupError(f"no reference scenes on track {p.relative_orbit} {start}..{end}")
    pick = np.unique(np.linspace(0, len(scenes) - 1, min(max_scenes, len(scenes))).round())
    stack = np.stack([read_db(scenes[int(i)].hrefs[band], grid) for i in pick])
    with np.errstate(all="ignore"):
        med: np.ndarray = np.nanmedian(stack, axis=0).astype("float32")
        return med


def cache_db(arr: np.ndarray, grid: Grid, path: Path) -> Path:
    """Store dB as int16 hundredths (nodata -32768), tiled deflate."""
    path.parent.mkdir(parents=True, exist_ok=True)
    q = np.where(np.isfinite(arr), np.round(arr * 100), CACHE_NODATA).astype("int16")
    with rasterio.open(
        path, "w", driver="GTiff", height=grid.height, width=grid.width, count=1, dtype="int16",
        crs=grid.crs, transform=grid.transform, nodata=CACHE_NODATA, tiled=True,
        compress="deflate",
    ) as dst:  # fmt: skip
        dst.write(q, 1)
    return path


def load_db(path: Path) -> np.ndarray:
    with rasterio.open(path) as src:
        q = src.read(1)
    return np.where(q == CACHE_NODATA, np.nan, q / 100).astype("float32")
