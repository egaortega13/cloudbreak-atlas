from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("segmentation_models_pytorch")

from floodlens.ml.sen1floods11 import load_chip  # noqa: E402
from floodlens.ml.unet import build_model, fit, predict  # noqa: E402

NORM = ((-10.0, 4.0), (-17.0, 4.0))
RNG = np.random.default_rng(0)


@pytest.fixture(scope="module")
def model() -> "torch.nn.Module":
    torch.manual_seed(0)
    return build_model(encoder_weights=None).eval()


def test_predict_shape_odd_size(model: "torch.nn.Module") -> None:
    x = RNG.normal(-12, 4, (2, 700, 530)).astype("float32")
    p = predict(model, NORM, x, tile=256, overlap=32, device="cpu")
    assert p.shape == (700, 530) and p.dtype == np.float32
    assert np.nanmin(p) >= 0 and np.nanmax(p) <= 1


def test_predict_nan_input(model: "torch.nn.Module") -> None:
    x = RNG.normal(-12, 4, (2, 96, 96)).astype("float32")
    x[0, :10, :10] = np.nan
    x[1, 50:60, 50:60] = np.nan
    p = predict(model, NORM, x, tile=64, overlap=16, device="cpu")
    assert np.isnan(p[:10, :10]).all() and np.isnan(p[50:60, 50:60]).all()
    assert np.isfinite(p[20:40, 20:40]).all()


def test_fit_reduces_loss() -> None:
    torch.manual_seed(0)
    m = build_model(encoder_weights=None)
    root = Path("tests/fixtures/sen1floods11")
    chips = [load_chip(c, root) for c in ("Ghana_313799", "Ghana_313799b")]
    losses = fit(m, chips, NORM, steps=6, lr=1e-3, device="cpu", batch=2)
    assert len(losses) == 6 and losses[-1] < losses[0]
