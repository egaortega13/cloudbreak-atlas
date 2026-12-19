"""U-Net (ResNet-34 encoder) water segmentation on Sentinel-1 VV/VH dB, trained on
Sen1Floods11 hand labels (PRD §9.1 step 6b)."""

import copy
import logging
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn.functional as F

from floodlens.ml.sen1floods11 import ROOT, load_chip, split_ids
from floodlens.validate.metrics import Counts, confusion, csi

log = logging.getLogger(__name__)
MODEL = Path("models/unet_s1f11.pt")
Norm = tuple[tuple[float, float], tuple[float, float]]  # (mean, std) dB for VV, VH
Chip = tuple[np.ndarray, np.ndarray]


def build_model(encoder_weights: str | None = "imagenet") -> torch.nn.Module:
    import segmentation_models_pytorch as smp

    model: torch.nn.Module = smp.Unet(
        "resnet34", encoder_weights=encoder_weights, in_channels=2, classes=1
    )
    return model


def _device(device: str | None) -> str:
    return device or ("cuda" if torch.cuda.is_available() else "cpu")


def normalise(x: np.ndarray, norm: Norm) -> np.ndarray:
    """(x - mean) / std per band; NaN -> 0, the band mean."""
    out = np.stack([(x[i] - norm[i][0]) / norm[i][1] for i in range(2)]).astype("float32")
    return np.asarray(np.nan_to_num(out, nan=0.0), dtype="float32")


def band_norm(chips: list[Chip]) -> Norm:
    vv = np.concatenate([c[0][0].ravel() for c in chips])
    vh = np.concatenate([c[0][1].ravel() for c in chips])
    return (
        (float(np.nanmean(vv)), float(np.nanstd(vv))),
        (float(np.nanmean(vh)), float(np.nanstd(vh))),
    )


def _augment(x: np.ndarray, y: np.ndarray, rng: np.random.Generator) -> Chip:
    k = int(rng.integers(4))
    x, y = np.rot90(x, k, axes=(1, 2)), np.rot90(y, k)
    if rng.random() < 0.5:
        x, y = x[:, :, ::-1], y[:, ::-1]
    return np.ascontiguousarray(x), np.ascontiguousarray(y)


def _loss(logits: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
    """BCE + soft Dice over labelled pixels only (y == -1 is no data)."""
    mask = (y >= 0).float()
    target = y.clamp(min=0).float()
    bce = F.binary_cross_entropy_with_logits(logits, target, weight=mask, reduction="sum")
    bce = bce / mask.sum().clamp(min=1)
    p = torch.sigmoid(logits) * mask
    dice = 1 - (2 * (p * target).sum() + 1) / (p.sum() + (target * mask).sum() + 1)
    return bce + dice


def fit(
    model: torch.nn.Module,
    chips: list[Chip],
    norm: Norm,
    steps: int,
    lr: float,
    device: str | None = None,
    batch: int = 8,
    optimizer: torch.optim.Optimizer | None = None,
    rng: np.random.Generator | None = None,
) -> list[float]:
    """`steps` optimisation steps on random augmented batches; returns the loss per step."""
    dev = _device(device)
    model.to(dev).train()
    opt = optimizer or torch.optim.AdamW(model.parameters(), lr=lr)
    rng = rng or np.random.default_rng(0)
    amp = dev == "cuda"
    scaler = torch.amp.grad_scaler.GradScaler(enabled=amp)
    losses = []
    for _ in range(steps):
        pick = rng.integers(len(chips), size=batch)
        pairs = [_augment(normalise(chips[i][0], norm), chips[i][1], rng) for i in pick]
        x = torch.from_numpy(np.stack([p[0] for p in pairs])).to(dev)
        y = torch.from_numpy(np.stack([p[1] for p in pairs])[:, None]).to(dev)
        opt.zero_grad(set_to_none=True)
        with torch.autocast(device_type=dev, enabled=amp):
            logits = model(x)
        loss = _loss(logits.float(), y)
        scaler.scale(loss).backward()  # type: ignore[no-untyped-call]
        scaler.step(opt)
        scaler.update()
        losses.append(float(loss.detach()))
    return losses


@torch.no_grad()
def predict(
    model: torch.nn.Module,
    norm: Norm,
    x_db: np.ndarray,
    tile: int = 512,
    overlap: int = 64,
    device: str | None = None,
    batch: int = 8,
) -> np.ndarray:
    """Water probability [H,W] by overlapping tiles blended with a Hann window; NaN where
    any input band is NaN."""
    dev = _device(device)
    model.to(dev).eval()
    h, w = x_db.shape[1:]
    ph, pw = max(h, tile), max(w, tile)
    x = np.zeros((2, ph, pw), "float32")
    x[:, :h, :w] = normalise(x_db, norm)
    step = tile - overlap
    rows = sorted({min(r, ph - tile) for r in range(0, ph - tile + step, step)})
    cols = sorted({min(c, pw - tile) for c in range(0, pw - tile + step, step)})
    win = np.outer(np.hanning(tile), np.hanning(tile)).astype("float32") + 1e-3
    acc = np.zeros((ph, pw), "float32")
    wsum = np.zeros((ph, pw), "float32")
    spots = [(r, c) for r in rows for c in cols]
    for i in range(0, len(spots), batch):
        part = spots[i : i + batch]
        xb = torch.from_numpy(np.stack([x[:, r : r + tile, c : c + tile] for r, c in part]))
        with torch.autocast(device_type=dev, enabled=dev == "cuda"):
            prob = torch.sigmoid(model(xb.to(dev)).float())[:, 0].cpu().numpy()
        for (r, c), pr in zip(part, prob, strict=True):
            acc[r : r + tile, c : c + tile] += pr * win
            wsum[r : r + tile, c : c + tile] += win
    out = (acc / wsum)[:h, :w]
    out[np.isnan(x_db).any(axis=0)] = np.nan
    return out


def _valid_csi(model: torch.nn.Module, chips: list[Chip], norm: Norm, device: str) -> float:
    total = Counts(0, 0, 0, 0)
    for x, y in chips:
        p = predict(model, norm, x, device=device)
        total = total + confusion(p >= 0.5, y == 1, (y >= 0) & np.isfinite(p))
    return csi(total) or 0.0


def train(
    root: Path = ROOT,
    out: Path = MODEL,
    epochs: int = 60,
    batch: int = 8,
    lr: float = 1e-3,
    seed: int = 42,
) -> dict[str, Any]:
    """Train on the train split, keep the epoch with the best valid CSI."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    dev = _device(None)
    train_chips = [load_chip(c, root) for c in split_ids("train", root)]
    valid_chips = [load_chip(c, root) for c in split_ids("valid", root)]
    norm = band_norm(train_chips)
    model = build_model()
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    steps = max(1, len(train_chips) // batch)
    best: dict[str, Any] = {"valid_csi": -1.0}
    for epoch in range(epochs):
        losses = fit(model, train_chips, norm, steps, lr, dev, batch, opt, rng)
        sched.step()
        score = _valid_csi(model, valid_chips, norm, dev)
        log.info("epoch %d loss %.4f valid CSI %.4f", epoch, np.mean(losses), score)
        if score > best["valid_csi"]:
            best = {
                "epoch": epoch,
                "valid_csi": score,
                "norm": norm,
                "state_dict": copy.deepcopy(model.state_dict()),
            }
    out.parent.mkdir(parents=True, exist_ok=True)
    torch.save(best, out)
    return {"epoch": best["epoch"], "valid_csi": best["valid_csi"], "norm": norm}


def load_model(path: Path = MODEL) -> tuple[torch.nn.Module, Norm]:
    ckpt = torch.load(path, map_location="cpu", weights_only=False)
    model = build_model(encoder_weights=None)
    model.load_state_dict(ckpt["state_dict"])
    return model.eval(), ckpt["norm"]
