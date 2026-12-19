from pathlib import Path
from typing import Any

import yaml

REQUIRED_KEYS = ("url", "access", "latency", "licence", "status")
STATUSES = {"unverified", "verified", "fallback", "blocked"}


def load_sources(path: Path = Path("config/sources.yaml")) -> dict[str, dict[str, Any]]:
    """Load the source registry; raise ValueError naming the first malformed source."""
    sources: dict[str, dict[str, Any]] = yaml.safe_load(path.read_text())["sources"]
    for name, src in sources.items():
        missing = [k for k in REQUIRED_KEYS if k not in src]
        if missing:
            raise ValueError(f"source {name!r} is missing {missing}")
        if src["status"] not in STATUSES:
            raise ValueError(f"source {name!r} has invalid status {src['status']!r}")
    return sources


def load_aoi(path: Path = Path("config/sources.yaml")) -> tuple[float, float, float, float]:
    """AOI bbox as (lon_min, lat_min, lon_max, lat_max)."""
    lon_min, lat_min, lon_max, lat_max = yaml.safe_load(path.read_text())["aoi_bbox"]
    return float(lon_min), float(lat_min), float(lon_max), float(lat_max)


def load_kabkota_codes(path: Path = Path("config/sources.yaml")) -> list[str]:
    """Kemendagri kab/kota codes in scope ("NN.NN")."""
    return [str(c) for c in yaml.safe_load(path.read_text())["kabkota_codes"]]
