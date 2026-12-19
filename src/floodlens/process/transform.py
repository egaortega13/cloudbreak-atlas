"""Run the dbt project (staging -> evidence -> gold marts) for one pipeline run."""

import json
from pathlib import Path

from dbt.cli.main import dbtRunner

from floodlens.lake import connect
from floodlens.process.vulnerability import load_vulnerability_method
from floodlens.settings import Settings

DBT_DIR = Path("dbt")
BRONZE_TABLES = (
    "petabencana_reports", "bpbd_gauges", "bmkg_warnings", "rain", "gfm_kelurahan", "_runs"
)  # fmt: skip
# Hours after which a source counts as stale (PRD §9.3). Rain: IMERG Early lags up to
# 4.9 h, plus the hourly cadence and Actions start delay.
MAX_AGE_HOURS = {"rain": 8, "bmkg_cap": 3, "petabencana_reports": 2, "bpbd_gauges": 3, "gfm": 24}
GOLD = ("kelurahan_status", "source_status", "kelurahan_vulnerability")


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
    inputs = f"{settings.lake_root}/static/vulnerability_inputs.parquet"
    return {
        **settings.method,
        **has,
        "vuln": vuln,
        "has_vulnerability_inputs": con.execute(
            f"select count(*) > 0 from glob('{inputs}')"
        ).fetchone()
        == (True,),
        "method_version": settings.method_version,
        "lake_root": settings.lake_root,
        "run_ts": settings.run_ts.isoformat(),
        "run_partition": f"{settings.run_ts:%Y%m%dT%H}",
        **{f"max_age_{s}": h for s, h in MAX_AGE_HOURS.items()},
    }


def dbt_target(settings: Settings) -> str:
    """profiles.yml target: `r2` adds the R2 secret to dbt's own DuckDB session."""
    return "r2" if settings.lake_root.startswith("r2://") else "lake"


def run_dbt(settings: Settings) -> None:
    if "://" not in settings.lake_root:
        for name in GOLD:
            part = Path(settings.lake_root) / "gold" / name / f"run_ts={settings.run_ts:%Y%m%dT%H}"
            part.mkdir(parents=True, exist_ok=True)
    args = ["build", "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    args += ["--target", dbt_target(settings)]
    result = dbtRunner().invoke([*args, "--vars", json.dumps(dbt_vars(settings))])
    if not result.success:
        raise RuntimeError(f"dbt build failed: {result.exception or 'see dbt/logs/dbt.log'}")
