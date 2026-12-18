"""The hourly run: ingest every source (failures isolated), transform, publish."""

import importlib
import logging
import os
from pathlib import Path

import httpx

from floodlens.lake import connect, write_quarantine, write_run
from floodlens.process.transform import run_dbt
from floodlens.publish.now import write_public
from floodlens.settings import Settings

log = logging.getLogger(__name__)

# source id (as in mart_source_status) -> (floodlens.ingest module, required env vars)
INGESTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "petabencana_reports": ("petabencana", ()),
    "bpbd_gauges": ("bpbd", ()),
    "bmkg_cap": ("bmkg", ()),
    "rain": ("rain", ("EARTHDATA_TOKEN",)),
    "gfm": ("gfm", ("GFM_USER", "GFM_PASS")),
}


def run_hourly(settings: Settings, out_dir: Path = Path("dist/public")) -> int:
    """1 if any ingest raised; missing credentials are recorded (stale) but not a failure."""
    con = connect(settings)
    failed = False
    for source, (module, env) in INGESTS.items():
        if not all(os.environ.get(k) for k in env):
            write_run(con, settings, source, "failed", 0, "no credentials")
            continue
        try:
            rows = importlib.import_module(f"floodlens.ingest.{module}").ingest(settings, con)
        except Exception as exc:  # isolate: one source must not stop the others
            failed = True
            error = f"{type(exc).__name__}: {exc}"[:500]
            log.exception("ingest %s failed", source)
            raw = exc.response.text if isinstance(exc, httpx.HTTPStatusError) else None
            write_quarantine(con, settings, source, error, raw)
            write_run(con, settings, source, "failed", 0, error)
        else:
            write_run(con, settings, source, "ok", rows, None)
    run_dbt(settings)
    write_public(settings, out_dir)
    return 1 if failed else 0
