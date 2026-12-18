"""Pure helpers for the M0 feasibility checks."""

import copy
import re
import statistics
from datetime import date, datetime
from typing import Any

BBox = tuple[float, float, float, float]  # lon_min, lat_min, lon_max, lat_max

REPORT_KEEP = {"pkey", "created_at", "disaster_type", "report_data", "tags", "url"}


def normalize_adm4(raw: str | int) -> str:
    """Return a Kemendagri desa/kelurahan code as NN.NN.NN.NNNN."""
    digits = re.sub(r"\D", "", str(raw))
    if len(digits) != 10:
        raise ValueError(f"not a 10-digit adm4 code: {raw!r}")
    return f"{digits[:2]}.{digits[2:4]}.{digits[4:6]}.{digits[6:]}"


def strip_personal(feature: dict[str, Any]) -> dict[str, Any]:
    """Copy of a crowd-report feature keeping only non-personal properties."""
    out = copy.deepcopy(feature)
    out["properties"] = {k: v for k, v in out["properties"].items() if k in REPORT_KEEP}
    return out


def _require_aware(*times: datetime) -> None:
    if any(t.tzinfo is None for t in times):
        raise ValueError("timezone-aware datetimes required")


def latency_hours(observed: datetime, available: datetime) -> float:
    _require_aware(observed, available)
    return (available - observed).total_seconds() / 3600


def revisit_stats(
    acquired: list[datetime], coverage: list[float], min_coverage: float = 0.8
) -> dict[str, float | int]:
    """Gap statistics between distinct UTC acquisition dates with enough AOI coverage."""
    _require_aware(*acquired)
    days: list[date] = sorted(
        {t.date() for t, c in zip(acquired, coverage, strict=True) if c >= min_coverage}
    )
    gaps = [(b - a).days for a, b in zip(days, days[1:], strict=False)]
    return {
        "n": len(days),
        "median_gap_days": float(statistics.median(gaps)) if gaps else float("nan"),
        "max_gap_days": float(max(gaps)) if gaps else float("nan"),
    }


def aoi_coverage(bbox: BBox, aoi: BBox) -> float:
    """Fraction of the AOI rectangle covered by bbox (planar lon/lat)."""
    w = min(bbox[2], aoi[2]) - max(bbox[0], aoi[0])
    h = min(bbox[3], aoi[3]) - max(bbox[1], aoi[1])
    if w <= 0 or h <= 0:
        return 0.0
    return (w * h) / ((aoi[2] - aoi[0]) * (aoi[3] - aoi[1]))


Ring = list[tuple[float, float]]


def _inside(x: float, y: float, ring: Ring) -> bool:
    inside = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:], strict=False):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def pass_coverage(rings: list[Ring], aoi: BBox, n: int = 50) -> float:
    """Fraction of the AOI inside any footprint of one pass (sampled on an n x n grid)."""
    dx, dy = (aoi[2] - aoi[0]) / n, (aoi[3] - aoi[1]) / n
    hits = sum(
        any(_inside(aoi[0] + (i + 0.5) * dx, aoi[1] + (j + 0.5) * dy, r) for r in rings)
        for i in range(n)
        for j in range(n)
    )
    return hits / (n * n)
