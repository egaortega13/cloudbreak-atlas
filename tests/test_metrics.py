import numpy as np
import pytest

from floodlens.validate.metrics import (
    Counts,
    confusion,
    csi,
    f1,
    false_alarm_rate,
    precision,
    recall,
)


def test_confusion_ignores_invalid() -> None:
    pred = np.array([1, 1, 0, 0, 1], bool)
    truth = np.array([1, 0, 1, 0, 1], bool)
    valid = np.array([1, 1, 1, 1, 0], bool)
    assert confusion(pred, truth, valid) == Counts(tp=1, fp=1, fn=1, tn=1)


def test_f1_csi_values() -> None:
    c = Counts(8, 2, 2, 88)
    assert precision(c) == pytest.approx(0.8) and recall(c) == pytest.approx(0.8)
    assert f1(c) == pytest.approx(0.8) and csi(c) == pytest.approx(8 / 12)
    assert false_alarm_rate(c) == pytest.approx(2 / 90)


def test_metrics_none_on_empty() -> None:
    empty = Counts(0, 0, 0, 5)
    assert csi(empty) is None and precision(empty) is None and f1(empty) is None
    assert false_alarm_rate(Counts(1, 0, 0, 0)) is None


def test_counts_add() -> None:
    assert Counts(1, 2, 3, 4) + Counts(1, 1, 1, 1) == Counts(2, 3, 4, 5)
