"""Status validation (M2 Task 13): hit rate, precision, false alarms and lead time per event."""

import pandas as pd
import pytest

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
