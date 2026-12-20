"""Status validation (PRD §9.4): how the replayed hourly status of each event compares with the
truth table. Flagged = reached "Indikasi banjir" (status >= 2) at any hour of the window."""

import math
import numbers
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from floodlens.lake import connect
from floodlens.process.sar_event import event_lake
from floodlens.settings import Settings
from floodlens.validate.truth import TRUTH_DIR

METRICS_OUT = Path("docs/validation/metrics.csv")
JSON_OUT = Path("web/src/data/validation.json")
FLAGGED = 2  # Indikasi banjir
WATCH = 1  # Waspada hujan


def _ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def metrics_from(gold: pd.DataFrame, truth: pd.DataFrame) -> dict[str, Any]:
    """gold: run_ts, kelurahan_code, status for every replayed hour; truth: kelurahan_code,
    first_seen_at (NaT for news-only kelurahan). Lead time: median hours from the start of the
    watch (status >= 1) still running in the hour before the first report, over truth
    kelurahan with such a watch; an earlier, ended watch in a long window does not count."""
    codes = set(gold.kelurahan_code)
    true = set(truth.kelurahan_code) & codes
    peak = gold.groupby("kelurahan_code").status.max()
    flagged = set(peak[peak >= FLAGGED].index)
    hours = {str(c): g.sort_values("run_ts") for c, g in gold.groupby("kelurahan_code")}
    leads = []
    seen_at = truth.dropna(subset=["first_seen_at"]).set_index("kelurahan_code").first_seen_at
    for key, seen in seen_at.items():
        code = str(key)
        if code not in hours:
            continue
        before = hours[code][hours[code].run_ts < seen]
        quiet = before[before.status < WATCH]
        episode = before[before.run_ts > quiet.run_ts.max()] if len(quiet) else before
        if len(episode):
            leads.append((seen - episode.run_ts.min()).total_seconds() / 3600)
    news_only: set[str] = set()
    if "n_reports" in truth:
        news_only = set(truth.loc[truth.n_reports.fillna(0) == 0, "kelurahan_code"]) & codes
    return {
        "n_kelurahan": len(codes),
        "n_truth": len(true),
        "n_flagged": len(flagged),
        "hit_rate": _ratio(len(flagged & true), len(true)),
        "precision": _ratio(len(flagged & true), len(flagged)),
        "false_alarm_rate": _ratio(len(flagged - true), len(codes - true)),
        "lead_time_h": float(pd.Series(leads).median()) if leads else None,
        "n_lead": len(leads),
        # Reports feed the status and are also truth; news-only kelurahan are independent.
        "n_news_only": len(news_only),
        "hit_rate_news_only": _ratio(len(flagged & news_only), len(news_only)),
    }


def status_metrics(event_id: str, settings: Settings) -> dict[str, Any]:
    lake = event_lake(event_id)
    gold = (
        connect(settings)
        .execute(
            "select run_ts, kelurahan_code, status from read_parquet("
            f"'{lake}/gold/kelurahan_status/*/part.parquet', hive_partitioning = false)"
        )
        .df()
    )
    truth = pd.read_csv(TRUTH_DIR / f"{event_id}.csv", dtype={"kelurahan_code": str})
    truth["first_seen_at"] = pd.to_datetime(truth.first_seen_at, utc=True)
    return {"event": event_id, **metrics_from(gold, truth)}


def _round(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def r(v: Any) -> Any:
        if isinstance(v, float):
            return None if math.isnan(v) else round(v, 3)
        return v

    return [{k: r(v) for k, v in rec.items()} for rec in records]


def validation_json(
    stage1: pd.DataFrame,
    stage2: pd.DataFrame,
    agreement: pd.DataFrame,
    status: list[dict[str, Any]],
    sar_mask: str,
    method_version: str,
) -> dict[str, Any]:
    def records(df: pd.DataFrame) -> list[dict[str, Any]]:
        clean = df.astype(object).where(df.notna(), None)
        return _round([{str(k): v for k, v in rec.items()} for rec in clean.to_dict("records")])

    return {
        "method_version": method_version,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "stage1": records(stage1),
        "stage2": records(stage2),
        "agreement": records(agreement),
        "status": _round(status),
        "sar_mask": sar_mask,
    }


def compare_metrics(
    published: dict[str, Any], reproduced: dict[str, Any], tol: float = 1e-3
) -> list[tuple[str, Any, Any]]:
    """Fields that differ, in published order: counts exactly, rates within tol, NaN == NaN."""
    diffs = []
    for key, p in published.items():
        r = reproduced.get(key)
        if key == "event" or p == r:
            continue
        if isinstance(p, numbers.Real) and isinstance(r, numbers.Real):
            if math.isnan(p) and math.isnan(r):
                continue
            exact = isinstance(p, numbers.Integral) and isinstance(r, numbers.Integral)
            if not exact and abs(float(p) - float(r)) <= tol:
                continue
        diffs.append((key, p, r))
    return diffs
