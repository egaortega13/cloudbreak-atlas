"""Validation events and their Sentinel-1 passes (PRD §9.4)."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

EVENTS = Path("config/validation_events.yaml")


@dataclass(frozen=True)
class PassRef:
    time: datetime
    orbit_state: str
    relative_orbit: int


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    window_start: datetime
    window_end: datetime
    passes: list[PassRef]
    truth: list[str]


def _utc(value: Any) -> datetime:
    ts = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return ts.astimezone(UTC)


def load_events(path: Path = EVENTS) -> dict[str, Event]:
    raw = yaml.safe_load(path.read_text(encoding="utf8"))["events"]
    return {
        key: Event(
            id=key,
            name=e["name"],
            window_start=_utc(e["window_start"]),
            window_end=_utc(e["window_end"]),
            passes=[
                PassRef(_utc(p["time"]), p["orbit_state"], int(p["relative_orbit"]))
                for p in e["passes"]
            ],
            truth=list(e["truth"]),
        )
        for key, e in raw.items()
    }


def reference_season(p: PassRef) -> tuple[date, date]:
    """Dry season (Jul-Sep) of the year before the pass: the change-detection reference."""
    year = p.time.year - 1
    return date(year, 7, 1), date(year, 9, 30)
