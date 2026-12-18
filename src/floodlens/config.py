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
