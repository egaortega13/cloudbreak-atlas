from pathlib import Path

import numpy as np

from floodlens.ml.sen1floods11 import load_chip, split_ids

ROOT = Path("tests/fixtures/sen1floods11")


def test_split_ids_fixture() -> None:
    assert split_ids("test", ROOT) == ["Ghana_313799", "Ghana_313799b"]


def test_load_chip_fixture() -> None:
    x, y = load_chip("Ghana_313799", ROOT)
    assert x.shape == (2, 32, 32) and x.dtype == np.float32
    assert y.shape == (32, 32) and y.dtype == np.int8
    assert set(np.unique(y)) <= {-1, 0, 1} and (y == 1).any()
    assert np.nanmax(x) < 5  # dB, not linear
