"""Replay a validation event (PRD §9.4) into its own lake, data/events/<id>: ingest the whole
window once, then run dbt hour by hour with method v1 as the live pipeline would have.

Leakage guard: every staging model keeps only rows observed at or before run_ts, and rain is
held back by IMERG Early's publication delay, so a row from later in the window cannot change
an earlier hour's status (Review Focus 4)."""

import logging
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from floodlens.events import load_events
from floodlens.ingest import gfm, imerg, petabencana, rain
from floodlens.lake import connect, write_bronze, write_run
from floodlens.process.sar_event import event_lake
from floodlens.process.transform import run_dbt
from floodlens.settings import Settings, load_settings

log = logging.getLogger(__name__)

# IMERG Early publishes a half-hour about 4-5 h after it ends (M1 ledger: up to 4.9 h); the
# replay hides it for 5 h so rain is no earlier than the live site would have had it.
REPLAY_RAIN_LATENCY_HOURS = 5
RAIN_LEAD = timedelta(hours=24)  # a full 24 h rain window at the first hour
REPORT_LEAD = timedelta(hours=6)  # the reports window at the first hour
REPLAYED = ("rain", "petabencana_reports")  # sources with an archive; the rest stay stale


def replay(settings: Settings, hours: list[datetime]) -> None:
    """dbt for each hour on a lake that already holds the whole window; each replayed source
    gets an ok run record at that hour, as an hourly ingest would have written."""
    con = connect(settings)
    for h in hours:
        s = replace(settings, run_ts=h)
        for source in REPLAYED:
            write_run(con, s, source, "ok", 0, None)
        run_dbt(s, {"replay_rain_latency_hours": REPLAY_RAIN_LATENCY_HOURS})


def backfill(event_id: str, step_hours: int = 1, replay_only: bool = False) -> Path:
    """replay_only: the window is already in bronze (e.g. after `sar_mask` changed)."""
    event = load_events()[event_id]
    start, end = event.window_start, event.window_end
    lake = Path(event_lake(event_id))
    settings = replace(load_settings(end, "v1"), lake_root=str(lake))
    con = connect(settings)
    hours = pd.date_range(start, end, freq=f"{step_hours}h", inclusive="left")
    if replay_only:
        replay(settings, [h.to_pydatetime() for h in hours])
        return lake
    static = lake / "static"
    static.mkdir(parents=True, exist_ok=True)
    live = load_settings(end, "v1")
    for name in ("kelurahan", "vulnerability_inputs"):
        src = Path(live.lake_root) / "static" / f"{name}.parquet"
        (static / f"{name}.parquet").write_bytes(src.read_bytes())
    df = imerg.fetch(start - RAIN_LEAD, set(), until=end)
    write_bronze(con, settings, "rain", rain.validate(df[df.obs_end <= pd.Timestamp(end)]))
    log.info("%s rain: %d rows", event_id, len(df))
    n = petabencana.ingest_archive(settings, con, start - REPORT_LEAD, end)
    log.info("%s reports: %d", event_id, n)
    for p in event.passes:
        s = replace(settings, run_ts=pd.Timestamp(p.time).ceil("h").to_pydatetime())
        log.info("%s gfm at %s: %d rows", event_id, s.run_ts, gfm.ingest(s, con))
    replay(settings, [h.to_pydatetime() for h in hours])
    return lake
