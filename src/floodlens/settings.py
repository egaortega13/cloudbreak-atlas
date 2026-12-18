import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

METHOD_DIR = Path("config/method")


@dataclass(frozen=True)
class Settings:
    lake_root: str
    run_ts: datetime
    method: dict[str, Any]
    method_version: str


def load_settings(run_ts: datetime | None = None, method_version: str = "v0") -> Settings:
    """Run settings; run_ts is floored to the start of its UTC hour."""
    ts = (run_ts or datetime.now(UTC)).astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    raw = yaml.safe_load((METHOD_DIR / f"{method_version}.yaml").read_text(encoding="utf8"))
    return Settings(
        lake_root=os.environ.get("FLOODLENS_LAKE", "data/lake").replace("\\", "/"),
        run_ts=ts,
        method={k: v["value"] for k, v in raw.items()},
        method_version=method_version,
    )
