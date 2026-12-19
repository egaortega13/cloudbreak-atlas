"""Run the dbt project (staging -> evidence -> gold marts) for one pipeline run."""

import json
import logging
from pathlib import Path

import duckdb
from dbt.cli.main import dbtRunner

from floodlens.lake import connect
from floodlens.process.vulnerability import load_vulnerability_method
from floodlens.settings import Settings

DBT_DIR = Path("dbt")
# A clock step fails one build in ~20 in the Airflow container; three tries make a replay of
# hundreds of hours finish.
DBT_ATTEMPTS = 3
log = logging.getLogger(__name__)
BRONZE_TABLES = (
    "petabencana_reports", "bpbd_gauges", "bmkg_warnings", "rain", "gfm_kelurahan",
    "sar_kelurahan", "_runs",
)  # fmt: skip
# Hours after which a source counts as stale (PRD §9.3). Rain: IMERG Early lags up to
# 4.9 h, plus the hourly cadence and Actions start delay.
MAX_AGE_HOURS = {"rain": 8, "bmkg_cap": 3, "petabencana_reports": 2, "bpbd_gauges": 3, "gfm": 24}
GOLD = ("kelurahan_status", "source_status", "kelurahan_vulnerability")


def static_exists(con: duckdb.DuckDBPyConnection, lake_root: str, name: str) -> bool:
    """Whether static/<name>.parquet exists. glob() returns a literal s3/r2 path unchecked,
    so list with a wildcard; a failed listing counts as missing (the layer then says so)."""
    try:
        rows = con.execute(
            f"select file from glob('{lake_root}/static/{name}*.parquet')"
        ).fetchall()
    except duckdb.Error:
        return False
    return any(
        r[0].endswith(f"/{name}.parquet") or r[0].endswith(f"\\{name}.parquet") for r in rows
    )


def dbt_vars(settings: Settings) -> dict[str, object]:
    con = connect(settings)
    has = {
        f"has_{t}": con.execute(
            f"select count(*) > 0 from glob('{settings.lake_root}/bronze/{t}/**/*.parquet')"
        ).fetchone()
        == (True,)
        for t in BRONZE_TABLES
    }
    vuln = load_vulnerability_method()
    vuln.pop("facility_categories")  # used by build-vulnerability only
    return {
        **settings.method,
        **has,
        "vuln": vuln,
        "has_vulnerability_inputs": static_exists(con, settings.lake_root, "vulnerability_inputs"),
        "method_version": settings.method_version,
        "lake_root": settings.lake_root,
        "run_ts": settings.run_ts.isoformat(),
        "run_partition": f"{settings.run_ts:%Y%m%dT%H}",
        **{f"max_age_{s}": h for s, h in MAX_AGE_HOURS.items()},
    }


def dbt_target(settings: Settings) -> str:
    """profiles.yml target: `r2` adds the R2 secret to dbt's own DuckDB session."""
    return "r2" if settings.lake_root.startswith("r2://") else "lake"


def run_dbt(
    settings: Settings, extra_vars: dict[str, object] | None = None, unit_tests: bool = False
) -> None:
    """dbt build, up to DBT_ATTEMPTS tries. The Airflow container's clock steps back (WSL2, up to
    ~1.3 s); dbt skips nodes created "before" the parse started, so that build fails, and the next
    is clean. Unit tests are code checks: pytest runs them (`unit_tests=True`), pipelines skip."""
    if "://" not in settings.lake_root:
        for name in GOLD:
            part = Path(settings.lake_root) / "gold" / name / f"run_ts={settings.run_ts:%Y%m%dT%H}"
            part.mkdir(parents=True, exist_ok=True)
    args = ["build", "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    args += ["--target", dbt_target(settings)]
    if not unit_tests:
        args += ["--exclude-resource-type", "unit_test"]
    args += ["--vars", json.dumps({**dbt_vars(settings), **(extra_vars or {})})]
    for attempt in range(1, DBT_ATTEMPTS + 1):
        result = dbtRunner().invoke(args)
        if result.success:
            return
        log.warning("dbt build failed (attempt %d of %d)", attempt, DBT_ATTEMPTS)
    raise RuntimeError(f"dbt build failed: {result.exception or 'see dbt/logs/dbt.log'}")
