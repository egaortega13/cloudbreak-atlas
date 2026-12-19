"""SAR Stage 2 (PRD §9.4): Otsu, U-Net and GFM per kelurahan on the local events, in open
kelurahan the pass observed; GFM agreement per pixel (reported, never used to pick); and the
v1 mask choice."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import rasterio

from floodlens.events import load_events
from floodlens.lake import connect, read_bronze
from floodlens.process.sar_event import _stamp, event_lake
from floodlens.settings import Settings
from floodlens.validate.metrics import Counts, csi, f1, false_alarm_rate, precision, recall
from floodlens.validate.truth import TRUTH_DIR

STAGE2_OUT = Path("docs/validation/sar_stage2_local.csv")
AGREEMENT_OUT = Path("docs/validation/sar_gfm_agreement.csv")
OWN = ("otsu", "unet")
TIE = 0.01  # pooled F1 differences below this are a tie


def _scores(c: Counts) -> dict[str, Any]:
    return {
        "tp": c.tp, "fp": c.fp, "fn": c.fn, "tn": c.tn, "precision": precision(c),
        "recall": recall(c), "f1": f1(c), "csi": csi(c), "false_alarm_rate": false_alarm_rate(c),
    }  # fmt: skip


def counts_by_method(
    sar: pd.DataFrame, truth_codes: set[str], built: pd.DataFrame, cfg: dict[str, Any]
) -> dict[str, tuple[int, Counts]]:
    """Per method: (kelurahan scored, counts). A kelurahan is scored when it is open (built
    share below the limit) and every method observed enough of it on some pass; it is flagged
    when any pass flags it."""
    open_codes = set(built.loc[built.built_share < cfg["open_built_share_max"], "code"])
    df = sar[sar.kelurahan_code.isin(open_codes)].copy()
    df["seen"] = df.observed_share >= cfg["observed_share_min"]
    df["flag"] = (
        df.seen
        & (df.flood_fraction >= cfg["sar_flag_fraction"])
        & (df.flooded_m2 >= cfg["sar_flag_min_m2"])
    )
    per = df.groupby(["method", "kelurahan_code"]).agg(seen=("seen", "any"), flag=("flag", "any"))
    methods = sorted(df.method.unique())
    seen_by_all = per.seen.unstack("method").reindex(columns=methods).fillna(False).all(axis=1)
    scored = set(seen_by_all[seen_by_all].index)
    out = {}
    for m in methods:
        flags = per.loc[m].flag if m in per.index.get_level_values(0) else pd.Series(dtype=bool)
        flagged = {c for c in scored if bool(flags.get(c, False))}
        truth = scored & truth_codes
        out[m] = (
            len(scored),
            Counts(
                tp=len(flagged & truth),
                fp=len(flagged - truth),
                fn=len(truth - flagged),
                tn=len(scored - flagged - truth),
            ),  # fmt: skip
        )
    return out


def score_event(
    sar: pd.DataFrame, truth_codes: set[str], built: pd.DataFrame, cfg: dict[str, Any]
) -> pd.DataFrame:
    rows = [
        {"method": m, "n_scored": n, **_scores(c)}
        for m, (n, c) in counts_by_method(sar, truth_codes, built, cfg).items()
    ]
    return pd.DataFrame(rows)


def built_share(settings: Settings) -> pd.DataFrame:
    v = pd.read_parquet(Path(settings.lake_root) / "static" / "vulnerability_inputs.parquet")
    return pd.DataFrame({"code": v.code, "built_share": v.built_ha * 1e4 / v.area_m2})


def stage2(settings: Settings, event_ids: list[str] | None = None) -> pd.DataFrame:
    """Per event and pooled over all events ("all")."""
    built = built_share(settings)
    rows: list[dict[str, Any]] = []
    pooled: dict[str, tuple[int, Counts]] = {}
    for eid in event_ids or list(load_events()):
        ev = replace(settings, lake_root=event_lake(eid))
        sar = read_bronze(connect(ev), ev, "sar_kelurahan")
        if sar is None or sar.empty:
            continue
        truth = set(pd.read_csv(TRUTH_DIR / f"{eid}.csv", dtype=str).kelurahan_code)
        for m, (n, c) in counts_by_method(sar, truth, built, settings.method).items():
            rows.append({"event": eid, "method": m, "n_scored": n, **_scores(c)})
            pn, pc = pooled.get(m, (0, Counts(0, 0, 0, 0)))
            pooled[m] = (pn + n, pc + c)
    rows += [
        {"event": "all", "method": m, "n_scored": n, **_scores(c)} for m, (n, c) in pooled.items()
    ]
    return pd.DataFrame(rows)


def agreement(event_ids: list[str] | None = None) -> pd.DataFrame:
    """Per pass and own method: the share of the AOI grid it assessed, and its pixel CSI
    against GFM over pixels both assessed."""
    rows = []
    for eid in event_ids or list(load_events()):
        sar_dir = Path(event_lake(eid)) / "sar"
        for p in load_events()[eid].passes:
            stamp = _stamp(p)
            gfm_path = sar_dir / f"{stamp}_gfm.tif"
            if not gfm_path.exists():
                continue
            with rasterio.open(gfm_path) as src:
                g = src.read(1)
            for m in OWN:
                path = sar_dir / f"{stamp}_{m}.tif"
                if not path.exists():
                    continue
                with rasterio.open(path) as src:
                    a = src.read(1)
                both = (a != 255) & (g != 255)
                inter = int(((a == 1) & (g == 1) & both).sum())
                union = int((((a == 1) | (g == 1)) & both).sum())
                rows.append({"event": eid, "pass_time": p.time, "method": m,
                             "valid_share": float((a != 255).mean()),
                             "pixels_both": int(both.sum()),
                             "csi_vs_gfm": inter / union if union else None})  # fmt: skip
    return pd.DataFrame(rows)


def choose_mask(stage2_table: pd.DataFrame, stage1_table: pd.DataFrame) -> str:
    """Highest pooled F1 wins. A tie (< 0.01) between the own methods goes to the better
    Stage 1 CSI; GFM wins a tie against an own method (no Stage 1 score; proven product)."""
    pooled = stage2_table[stage2_table.event == "all"].set_index("method").f1
    pooled = pooled.astype(float).fillna(0.0)
    best = float(pooled.max())
    tied = [m for m, v in pooled.items() if best - v < TIE]
    if len(tied) == 1:
        return str(tied[0])
    if "gfm" in tied:
        return "gfm"
    s1 = stage1_table.set_index("method").csi.astype(float)
    return str(max(tied, key=lambda m: float(s1.get(m, np.nan))))
