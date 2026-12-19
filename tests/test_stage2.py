import pandas as pd
import pytest

from floodlens.validate.stage2 import choose_mask, score_event

CFG = {
    "open_built_share_max": 0.5,
    "observed_share_min": 0.5,
    "sar_flag_fraction": 0.05,
    "sar_flag_min_m2": 10000,
}
T = pd.Timestamp("2025-03-03T22:25", tz="UTC")


def _row(code: str, method: str, frac: float, flooded: float, share: float = 1.0) -> dict:  # type: ignore[type-arg]
    return {"pass_time": T, "method": method, "kelurahan_code": code, "flood_fraction": frac,
            "flooded_m2": flooded, "observed_share": share}  # fmt: skip


BUILT = pd.DataFrame({"code": ["A", "B", "C", "D", "E"], "built_share": [0.1, 0.1, 0.9, 0.1, 0.1]})


def test_scored_set_open_and_observed() -> None:
    sar = pd.DataFrame(
        [_row("A", m, 0.2, 50000) for m in ("otsu", "gfm")]
        + [_row("C", m, 0.2, 50000) for m in ("otsu", "gfm")]  # built-up: excluded
        + [_row("D", m, 0.2, 50000, share=0.3) for m in ("otsu", "gfm")]  # barely observed
    )
    out = score_event(sar, truth_codes={"A"}, built=BUILT, cfg=CFG).set_index("method")
    assert (out.n_scored == 1).all() and (out.tp == 1).all()


def test_flag_rule_matches_v1() -> None:
    sar = pd.DataFrame(
        [_row("A", "otsu", 0.05, 10000), _row("B", "otsu", 0.049, 50000),
         _row("D", "otsu", 0.5, 9999)]
    )  # fmt: skip
    out = score_event(sar, truth_codes=set(), built=BUILT, cfg=CFG).iloc[0]
    assert out.fp == 1 and out.tn == 2


def test_scored_set_is_common_to_all_methods() -> None:
    sar = pd.DataFrame([_row("A", "otsu", 0.2, 50000), _row("A", "gfm", 0.0, 0),
                        _row("B", "otsu", 0.2, 50000)])  # fmt: skip
    out = score_event(sar, truth_codes={"A", "B"}, built=BUILT, cfg=CFG).set_index("method")
    assert (out.n_scored == 1).all()
    assert out.loc["otsu", "tp"] == 1 and out.loc["gfm", "fn"] == 1


def _stage2(f1s: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame([{"event": "all", "method": m, "f1": v} for m, v in f1s.items()])


STAGE1 = pd.DataFrame({"method": ["otsu", "unet"], "csi": [0.40, 0.66]})


@pytest.mark.parametrize(
    ("f1s", "stage1", "winner"),
    [
        ({"unet": 0.60, "otsu": 0.40, "gfm": 0.30}, STAGE1, "unet"),
        ({"otsu": 0.500, "unet": 0.505, "gfm": 0.1},
         pd.DataFrame({"method": ["otsu", "unet"], "csi": [0.7, 0.6]}), "otsu"),
        ({"gfm": 0.50, "unet": 0.505, "otsu": 0.2}, STAGE1, "gfm"),
    ],
)  # fmt: skip
def test_choose_mask_tiebreaks(f1s: dict[str, float], stage1: pd.DataFrame, winner: str) -> None:
    assert choose_mask(_stage2(f1s), stage1) == winner


def test_choose_mask_none_f1_is_zero() -> None:
    assert choose_mask(_stage2({"otsu": float("nan"), "gfm": 0.2}), STAGE1) == "gfm"
