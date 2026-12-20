"""Status validation (M2 Task 13): hit rate, precision, false alarms and lead time per event."""

from pathlib import Path

import pandas as pd
import pytest

from floodlens.lake import connect
from floodlens.settings import Settings
from floodlens.validate.status import metrics_from, validation_json

T0 = pd.Timestamp("2020-01-01T00:00Z")


def _gold() -> pd.DataFrame:
    """k1 (truth): watch from T0+1 h, flagged at T0+4 h. k2 (not truth): watch only."""
    rows = []
    for h in range(6):
        t = T0 + pd.Timedelta(hours=h)
        rows.append(
            {"run_ts": t, "kelurahan_code": "k1", "status": 0 if h < 1 else (1 if h < 4 else 2)}
        )
        rows.append({"run_ts": t, "kelurahan_code": "k2", "status": 1 if h == 2 else 0})
    return pd.DataFrame(rows)


def test_status_metrics() -> None:
    truth = pd.DataFrame({"kelurahan_code": ["k1"], "first_seen_at": [T0 + pd.Timedelta(hours=4)]})
    m = metrics_from(_gold(), truth)
    assert m["hit_rate"] == 1.0
    assert m["precision"] == 1.0
    assert m["false_alarm_rate"] == 0.0
    assert m["lead_time_h"] == pytest.approx(3.0)
    assert (m["n_truth"], m["n_flagged"], m["n_kelurahan"]) == (1, 1, 2)


def test_lead_time_none_without_watch_before_report() -> None:
    truth = pd.DataFrame({"kelurahan_code": ["k1"], "first_seen_at": [T0]})
    assert metrics_from(_gold(), truth)["lead_time_h"] is None


def test_validation_json_keys() -> None:
    one = pd.DataFrame({"method": ["otsu"], "f1": [0.12345]})
    out = validation_json(one, one, one, [{"event": "e", "hit_rate": 0.66666}], "gfm", "v1")
    assert list(out) == [
        "method_version", "generated_at", "stage1", "stage2", "agreement", "status", "sar_mask"
    ]  # fmt: skip
    assert out["stage1"][0]["f1"] == 0.123
    assert out["status"][0]["hit_rate"] == 0.667


def test_status_metrics_reads_partitioned_gold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    """Gold sits under run_ts=YYYYMMDDTHH/; the column, not the hive string, is the time."""
    from floodlens.validate import status

    con = connect(settings)
    for h, s in enumerate([1, 1, 2]):
        part = tmp_path / "gold" / "kelurahan_status" / f"run_ts=2020010{h + 1}T00"
        part.mkdir(parents=True)
        t = T0 + pd.Timedelta(hours=h)
        con.execute(
            f"copy (select '{t.isoformat()}'::timestamptz as run_ts, 'k1' as kelurahan_code, "
            f"{s} as status) to '{(part / 'part.parquet').as_posix()}' (format parquet)"
        )
    (tmp_path / "e.csv").write_text(
        f"kelurahan_code,first_seen_at\nk1,{T0 + pd.Timedelta(hours=2)}\n"
    )
    monkeypatch.setattr(status, "event_lake", lambda _: tmp_path.as_posix())
    monkeypatch.setattr(status, "TRUTH_DIR", tmp_path)
    assert status.status_metrics("e", settings)["lead_time_h"] == pytest.approx(2.0)


def test_hit_rate_news_only_excludes_report_truth() -> None:
    """Reports drive the status and are truth too; news-only truth is the independent check."""
    truth = pd.DataFrame(
        {"kelurahan_code": ["k1", "k2"], "first_seen_at": [T0 + pd.Timedelta(hours=4), pd.NaT],
         "n_reports": [3, 0], "n_news": [0, 1]}
    )  # fmt: skip
    m = metrics_from(_gold(), truth)
    assert m["n_news_only"] == 1
    assert m["hit_rate_news_only"] == 0.0  # k2 never reached status 2


def test_lead_time_counts_only_the_watch_running_into_the_report() -> None:
    """An earlier storm in a long window must not stretch the lead time: only the contiguous
    watch ending just before the first report counts."""
    rows = []
    for h, s in enumerate([1, 0, 1, 1, 2]):
        rows.append({"run_ts": T0 + pd.Timedelta(hours=h), "kelurahan_code": "k1", "status": s})
    truth = pd.DataFrame({"kelurahan_code": ["k1"], "first_seen_at": [T0 + pd.Timedelta(hours=4)]})
    assert metrics_from(pd.DataFrame(rows), truth)["lead_time_h"] == pytest.approx(2.0)


PUBLISHED_2025_03 = {
    "event": "2025-03", "n_kelurahan": 1505, "n_truth": 59, "n_flagged": 36,
    "hit_rate": 0.5763, "precision": 0.9444, "false_alarm_rate": 0.0014,
    "lead_time_h": 7.5382, "n_lead": 24, "n_news_only": 25, "hit_rate_news_only": 0.0,
}  # fmt: skip


def test_compare_metrics_equal_within_tolerance() -> None:
    from floodlens.validate.status import compare_metrics

    published = {"hit_rate": 0.5763, "lead_time_h": float("nan"), "n_flagged": 36}
    reproduced = {"hit_rate": 0.57634, "lead_time_h": float("nan"), "n_flagged": 36}
    assert compare_metrics(published, reproduced) == []


def test_check_event_reports_mismatch() -> None:
    from floodlens.validate.status import compare_metrics

    reproduced = {**PUBLISHED_2025_03, "n_flagged": 37, "precision": 0.90}
    assert compare_metrics(PUBLISHED_2025_03, reproduced) == [
        ("n_flagged", 36, 37),
        ("precision", 0.9444, 0.90),
    ]


def test_check_event_cli_exit_code(monkeypatch: pytest.MonkeyPatch) -> None:
    from floodlens.__main__ import main
    from floodlens.validate import status as st

    monkeypatch.setattr(st, "status_metrics", lambda e, s: dict(PUBLISHED_2025_03))
    assert main(["check-event", "2025-03"]) == 0
    monkeypatch.setattr(st, "status_metrics", lambda e, s: {**PUBLISHED_2025_03, "n_flagged": 1})
    assert main(["check-event", "2025-03"]) == 1
