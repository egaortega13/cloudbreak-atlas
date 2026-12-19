from pathlib import Path

import numpy as np

from floodlens.ml.sen1floods11 import load_chip
from floodlens.validate.stage1 import stage1

ROOT = Path("tests/fixtures/sen1floods11")


def test_stage1_pooled_counts() -> None:
    def oracle(chip_id: str, x: np.ndarray) -> np.ndarray:
        return (load_chip(chip_id, ROOT)[1] == 1).astype("float32")

    df = stage1(ROOT, predictor=oracle).set_index("method")
    assert list(df.index) == ["otsu", "unet"]
    u = df.loc["unet"]
    assert u.fp == 0 and u.fn == 0 and u.csi == 1.0
    chips = ("Ghana_313799", "Ghana_313799b")
    labelled = sum(int((load_chip(c, ROOT)[1] >= 0).sum()) for c in chips)
    assert u.tp + u.tn == labelled
    assert df.loc["otsu"].tp + df.loc["otsu"].fp + df.loc["otsu"].fn + df.loc["otsu"].tn == labelled
