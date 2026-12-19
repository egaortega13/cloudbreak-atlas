import numpy as np
import pytest

from floodlens.process.otsu import change_mask, otsu_threshold, single_mask, tile_threshold

CFG = {
    "otsu_tile_px": 128,
    "otsu_ashman_d_min": 2.0,
    "otsu_min_class_share": 0.1,
    "water_db_max": -15.0,
}
RNG = np.random.default_rng(0)


def _masks(shape: tuple[int, int]) -> dict[str, np.ndarray]:
    z = np.zeros(shape, bool)
    return {"hand_ok": ~z, "perm_water": z.copy(), "built": z.copy(), "cropland": z.copy()}


def _scene(size: int = 512) -> tuple[np.ndarray, np.ndarray]:
    ref = RNG.normal(-8, 1, (size, size)).astype("float32")
    new = ref + RNG.normal(0, 0.3, ref.shape).astype("float32")
    return new, ref


def test_otsu_bimodal() -> None:
    v = np.concatenate([RNG.normal(-20, 1, 5000), RNG.normal(-8, 1, 5000)])
    assert -16 < otsu_threshold(v) < -12


def test_tile_threshold_none_when_unimodal() -> None:
    assert tile_threshold(RNG.normal(0, 1, (256, 256)), 128, 2.0, 0.1) is None


def test_change_mask_detects_drop() -> None:
    new, ref = _scene()
    # a flooded block in every tile row/col so some tiles are bimodal
    for r in range(0, 512, 128):
        for c in range(0, 512, 128):
            new[r + 20 : r + 80, c + 20 : c + 80] = RNG.normal(-20, 1, (60, 60))
    res = change_mask(new, ref, _masks(new.shape), CFG)
    block = np.zeros(new.shape, bool)
    for r in range(0, 512, 128):
        for c in range(0, 512, 128):
            block[r + 20 : r + 80, c + 20 : c + 80] = True
    assert res.flood[block].mean() > 0.95
    assert res.flood[~block].mean() < 0.01


def test_no_bimodal_tile_no_flood() -> None:
    new, ref = _scene()
    res = change_mask(new, ref, _masks(new.shape), CFG)
    assert res.flood.sum() == 0 and res.valid.all()


def test_nan_pixels_invalid() -> None:
    new, ref = _scene()
    new[:10] = np.nan
    ref[:, :10] = np.nan
    res = change_mask(new, ref, _masks(new.shape), CFG)
    assert not res.valid[:10].any() and not res.valid[:, :10].any()
    assert not res.flood[:10].any() and not res.flood[:, :10].any()


def test_masks_applied() -> None:
    new, ref = _scene(256)
    new[:] = ref
    new[50:180] = RNG.normal(-20, 1, (130, 256))  # straddles both tile rows -> bimodal
    m = _masks(new.shape)
    m["built"][:20] = True
    m["perm_water"][20:40] = True
    m["hand_ok"][40:60] = False
    m["cropland"][60:80] = True
    res = change_mask(new, ref, m, CFG)
    assert not res.valid[:40].any()
    assert not res.flood[40:60].any() and res.valid[40:60].all()
    assert res.cropland_flag[60:80].mean() > 0.95 and res.flood[60:80].mean() > 0.95
    assert not res.cropland_flag[80:].any()


def test_single_mask_threshold_and_fallback() -> None:
    vv = RNG.normal(-8, 1, (128, 128)).astype("float32")
    vv[:40] = RNG.normal(-22, 1, (40, 128))
    assert single_mask(vv, CFG)[:40].mean() > 0.95
    flat = RNG.normal(-8, 1, (64, 64)).astype("float32")
    flat[0, 0] = -30  # fallback threshold (-15 dB) still catches clear water
    out = single_mask(flat, CFG)
    assert out[0, 0] and out.sum() == 1


@pytest.mark.parametrize("value", [np.nan])
def test_otsu_threshold_ignores_nan(value: float) -> None:
    v = np.concatenate([RNG.normal(-20, 1, 5000), RNG.normal(-8, 1, 5000), [value] * 100])
    assert -16 < otsu_threshold(v) < -12
