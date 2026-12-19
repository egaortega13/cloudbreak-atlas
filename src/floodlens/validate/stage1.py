"""SAR Stage 1 (PRD §9.4): Otsu (single image) and the U-Net, per pixel, on the
Sen1Floods11 hand-labelled test split."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from floodlens.ml.sen1floods11 import ROOT, load_chip, split_ids
from floodlens.process.otsu import single_mask
from floodlens.settings import load_settings
from floodlens.validate.metrics import Counts, confusion, csi, f1, precision, recall

OUT = Path("docs/validation/sar_stage1_sen1floods11.csv")
Predictor = Callable[[str, np.ndarray], np.ndarray]  # (chip id, x dB [2,H,W]) -> probability


def _unet_predictor(model_path: Path) -> Predictor:
    from floodlens.ml.unet import load_model, predict

    model, norm = load_model(model_path)
    return lambda _chip, x: predict(model, norm, x)


def stage1(
    root: Path = ROOT, model_path: Path | None = None, predictor: Predictor | None = None
) -> pd.DataFrame:
    """Pooled confusion counts and scores over all test pixels with a label (and data)."""
    cfg = load_settings(method_version="v1").method
    if predictor is None:
        from floodlens.ml.unet import MODEL

        predictor = _unet_predictor(model_path or MODEL)
    totals = {"otsu": Counts(0, 0, 0, 0), "unet": Counts(0, 0, 0, 0)}
    for chip in split_ids("test", root):
        x, y = load_chip(chip, root)
        truth, labelled = y == 1, y >= 0
        totals["otsu"] += confusion(single_mask(x[0], cfg), truth, labelled)
        prob = predictor(chip, x)
        unet_pred = np.nan_to_num(prob, nan=0.0) >= cfg["unet_threshold"]
        totals["unet"] += confusion(unet_pred, truth, labelled)
    rows = []
    for method, c in totals.items():
        rows.append(
            {"method": method, "tp": c.tp, "fp": c.fp, "fn": c.fn, "tn": c.tn,
             "precision": precision(c), "recall": recall(c), "f1": f1(c), "csi": csi(c)}
        )  # fmt: skip
    return pd.DataFrame(rows)
