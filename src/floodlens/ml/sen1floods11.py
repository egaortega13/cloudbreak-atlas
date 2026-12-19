"""Sen1Floods11 v1.1 hand-labelled chips (Bonafilia et al. 2020, CC BY 4.0): S1 VV/VH in dB
and water labels, read from the public GCS bucket over HTTPS."""

from pathlib import Path
from typing import Literal

import httpx
import numpy as np
import rasterio

ROOT = Path("data/raw/sen1floods11")
BUCKET = "https://storage.googleapis.com/sen1floods11"
LIST = "https://storage.googleapis.com/storage/v1/b/sen1floods11/o"
PREFIXES = {
    "S1Hand": "v1.1/data/flood_events/HandLabeled/S1Hand/",
    "LabelHand": "v1.1/data/flood_events/HandLabeled/LabelHand/",
    "splits": "v1.1/splits/flood_handlabeled/",
}
Split = Literal["train", "valid", "test"]


def _names(client: httpx.Client, prefix: str) -> list[str]:
    names: list[str] = []
    token = None
    while True:
        params = {"prefix": prefix, "fields": "items(name),nextPageToken"}
        if token:
            params["pageToken"] = token
        body = client.get(LIST, params=params).raise_for_status().json()
        names += [i["name"] for i in body.get("items", [])]
        token = body.get("nextPageToken")
        if not token:
            return names


def fetch(dest: Path = ROOT) -> int:
    """Download S1Hand, LabelHand and the hand-labelled split CSVs; skip files already there."""
    written = 0
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        for folder, prefix in PREFIXES.items():
            (dest / folder).mkdir(parents=True, exist_ok=True)
            for name in _names(client, prefix):
                out = dest / folder / Path(name).name
                if out.exists() or name.endswith("/"):
                    continue
                out.write_bytes(client.get(f"{BUCKET}/{name}").raise_for_status().content)
                written += 1
    return written


def split_ids(split: Split, root: Path = ROOT) -> list[str]:
    lines = (root / "splits" / f"flood_{split}_data.csv").read_text().splitlines()
    return [ln.split(",")[0].removesuffix("_S1Hand.tif") for ln in lines if ln.strip()]


def load_chip(chip_id: str, root: Path = ROOT) -> tuple[np.ndarray, np.ndarray]:
    """x: float32 [2,H,W] VV,VH dB (NaN = no data); y: int8 [H,W] -1 no data, 0 dry, 1 water."""
    with rasterio.open(root / "S1Hand" / f"{chip_id}_S1Hand.tif") as src:
        x = src.read().astype("float32")
    with rasterio.open(root / "LabelHand" / f"{chip_id}_LabelHand.tif") as src:
        y = src.read(1).astype("int8")
    x[~np.isfinite(x)] = np.nan
    return x, y
