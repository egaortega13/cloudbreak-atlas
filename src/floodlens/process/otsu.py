"""Tile-based Otsu flood detection (PRD §9.1 steps 2-3): log-ratio change detection for the
event masks, and a single-image variant for the Sen1Floods11 Stage 1 test."""

from dataclasses import dataclass
from typing import Any

import numpy as np

EM_STEPS = 50
EM_SAMPLE = 4000  # values per tile for the mixture fit; enough for two means and spreads


@dataclass(frozen=True)
class MaskResult:
    flood: np.ndarray  # bool
    valid: np.ndarray  # bool: observed and assessable (not built-up, not permanent water)
    cropland_flag: np.ndarray  # bool: flood on cropland (possible paddy)


def otsu_threshold(values: np.ndarray, bins: int = 256) -> float:
    v = values[np.isfinite(values)]
    hist, edges = np.histogram(v, bins=bins)
    mids = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * mids) / np.maximum(w0, 1)
    m1 = (np.sum(hist * mids) - np.cumsum(hist * mids)) / np.maximum(w1, 1)
    between = w0 * w1 * (m0 - m1) ** 2
    # Well-separated modes leave a flat maximum across the empty gap: take its middle.
    best = np.flatnonzero(between >= between.max() * (1 - 1e-9))
    return float(edges[int(best[len(best) // 2]) + 1])


def _mixture(v: np.ndarray, t: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Two-Gaussian EM fit started from the Otsu split: weights, means, stds."""
    lo, hi = v[v < t], v[v >= t]
    w = np.array([lo.size, hi.size], float) / v.size
    mu = np.array([lo.mean(), hi.mean()])
    sd = np.array([lo.std(), hi.std()]) + 1e-6
    for _ in range(EM_STEPS):
        pdf = w / sd * np.exp(-0.5 * ((v[:, None] - mu) / sd) ** 2)
        r = pdf / np.maximum(pdf.sum(axis=1, keepdims=True), 1e-300)
        n = r.sum(axis=0) + 1e-12
        w, mu = n / v.size, (r * v[:, None]).sum(axis=0) / n
        sd = np.sqrt((r * (v[:, None] - mu) ** 2).sum(axis=0) / n) + 1e-6
    return w, mu, sd


def ashman_d(values: np.ndarray, t: float) -> float:
    """Ashman's D of a two-Gaussian fit; > 2 means two clearly separated modes."""
    v = values[np.isfinite(values)]
    if v.size > EM_SAMPLE:
        v = np.random.default_rng(0).choice(v, EM_SAMPLE, replace=False)
    _, mu, sd = _mixture(v, t)
    return float(np.sqrt(2) * abs(mu[0] - mu[1]) / np.sqrt(sd[0] ** 2 + sd[1] ** 2))


def tile_threshold(img: np.ndarray, tile_px: int, d_min: float, min_share: float) -> float | None:
    """Median Otsu threshold of the bimodal tiles, or None if no tile is bimodal."""
    found = []
    for r in range(0, img.shape[0], tile_px):
        for c in range(0, img.shape[1], tile_px):
            tile = img[r : r + tile_px, c : c + tile_px]
            v = tile[np.isfinite(tile)]
            if v.size < 0.5 * tile.size or v.size < 100:
                continue
            t = otsu_threshold(v)
            share = float((v < t).mean())
            if min(share, 1 - share) >= min_share and ashman_d(v, t) >= d_min:
                found.append(t)
    return float(np.median(found)) if found else None


def change_mask(
    new_db: np.ndarray, ref_db: np.ndarray, masks: dict[str, np.ndarray], cfg: dict[str, Any]
) -> MaskResult:
    """Flood = a backscatter drop (log-ratio below the tile-Otsu threshold) into water-like
    values, on low ground (HAND), outside built-up and permanent water."""
    valid = np.isfinite(new_db) & np.isfinite(ref_db) & ~masks["built"] & ~masks["perm_water"]
    lr = np.where(valid, new_db - ref_db, np.nan)
    t = tile_threshold(
        lr, int(cfg["otsu_tile_px"]), cfg["otsu_ashman_d_min"], cfg["otsu_min_class_share"]
    )
    if t is None:
        flood = np.zeros(lr.shape, bool)
    else:
        with np.errstate(invalid="ignore"):
            flood = valid & (lr < t) & (new_db < cfg["water_db_max"]) & masks["hand_ok"]
    return MaskResult(flood, valid, flood & masks["cropland"])


def single_mask(vv_db: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Water in one VV image: Otsu over the whole image if bimodal, else the fixed
    `water_db_max` threshold. NaN pixels are never water."""
    t = tile_threshold(
        vv_db, max(vv_db.shape), cfg["otsu_ashman_d_min"], cfg["otsu_min_class_share"]
    )
    with np.errstate(invalid="ignore"):
        return np.asarray(vv_db < (cfg["water_db_max"] if t is None else t))
