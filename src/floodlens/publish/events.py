"""Static timelines of the validation events for the History tab (PRD §8, M3).

Past events never change, so their files ship with the site (web/public/events/) instead of R2.
Each is built from the event's replay lake (`python -m floodlens backfill <id>`)."""

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

from floodlens.events import load_events
from floodlens.lake import connect
from floodlens.process.sar_event import event_lake
from floodlens.publish.now import Json, _iso
from floodlens.publish.timeline import build_timeline
from floodlens.settings import load_settings

EVENTS_DIR = Path("web/public/events")


def _write(path: Path, body: object) -> Path:
    path.write_text(json.dumps(body, ensure_ascii=False, allow_nan=False), encoding="utf8")
    return path


def publish_events(out_dir: Path = EVENTS_DIR, event_ids: list[str] | None = None) -> list[Path]:
    events = load_events()
    ids = event_ids or list(events)
    out_dir.mkdir(parents=True, exist_ok=True)
    index: list[Json] = []
    paths = []
    for eid in ids:
        ev = events[eid]
        s = replace(load_settings(ev.window_end, "v1"), lake_root=event_lake(eid))
        meta = {"id": eid, "name": ev.name, "window_start": _iso(ev.window_start),
                "window_end": _iso(ev.window_end)}  # fmt: skip
        # backfill.replay runs window_start .. window_end - 1 h
        tl = build_timeline(connect(s), s, ev.window_start, ev.window_end - timedelta(hours=1))
        paths.append(_write(out_dir / f"{eid}.json", {**tl, "event": meta}))
        index.append({**meta, "passes": [_iso(p.time) for p in ev.passes]})
    paths.append(_write(out_dir / "index.json", index))
    return paths
