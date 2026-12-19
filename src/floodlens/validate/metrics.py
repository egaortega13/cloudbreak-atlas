"""Confusion counts and skill scores. A score with a zero denominator is None, never 0."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Counts:
    tp: int
    fp: int
    fn: int
    tn: int

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(
            self.tp + other.tp, self.fp + other.fp, self.fn + other.fn, self.tn + other.tn
        )


def confusion(pred: np.ndarray, truth: np.ndarray, valid: np.ndarray) -> Counts:
    p, t = pred[valid].astype(bool), truth[valid].astype(bool)
    return Counts(
        tp=int((p & t).sum()), fp=int((p & ~t).sum()), fn=int((~p & t).sum()),
        tn=int((~p & ~t).sum()),
    )  # fmt: skip


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def precision(c: Counts) -> float | None:
    return _ratio(c.tp, c.tp + c.fp)


def recall(c: Counts) -> float | None:
    return _ratio(c.tp, c.tp + c.fn)


def f1(c: Counts) -> float | None:
    return _ratio(2 * c.tp, 2 * c.tp + c.fp + c.fn)


def csi(c: Counts) -> float | None:
    return _ratio(c.tp, c.tp + c.fp + c.fn)


def false_alarm_rate(c: Counts) -> float | None:
    """False positives over all true negatives' population (fp / (fp + tn))."""
    return _ratio(c.fp, c.fp + c.tn)
