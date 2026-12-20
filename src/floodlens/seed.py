"""Public replay seed (PRD §8, ADR 0008): one event's bronze and static tables as a small
tarball, so anyone can replay the event without source accounts.

The download is untrusted: its sha256 must match the pin in config/seeds.yaml before anything
is extracted, and extraction uses tarfile's "data" filter (no absolute paths, no "..", no
links out of the lake)."""

import gzip
import hashlib
import io
import tarfile
from pathlib import Path

import httpx
import yaml

from floodlens.process.sar_event import event_lake

SEEDS = Path("config/seeds.yaml")
PARTS = ("bronze", "static")  # gold and sar are rebuilt by the replay, never shipped


class SeedError(Exception):
    pass


def build_seed(event_id: str, out_dir: Path = Path("dist/seed")) -> tuple[Path, str]:
    """Write <out_dir>/<event_id>.tar.gz; byte-identical on a rebuild (sorted, mtime 0)."""
    lake = Path(event_lake(event_id))
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{event_id}.tar.gz"
    files = sorted(f for part in PARTS for f in (lake / part).rglob("*") if f.is_file())
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w") as tar:
            for f in files:
                info = tarfile.TarInfo(f.relative_to(lake).as_posix())
                info.size = f.stat().st_size
                info.mode = 0o644
                tar.addfile(info, io.BytesIO(f.read_bytes()))
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def fetch_seed(event_id: str, client: httpx.Client | None = None, seeds_path: Path = SEEDS) -> Path:
    """Download, verify and extract the event's seed into data/events/<id>; returns the lake."""
    lake = Path(event_lake(event_id))
    if lake.exists():
        raise SeedError(f"{lake.as_posix()} already exists; delete it to reproduce from the seed")
    pin = yaml.safe_load(seeds_path.read_text(encoding="utf8"))["seeds"][event_id]
    limit = int(pin["bytes"]) * 2
    with client or httpx.Client(timeout=120, follow_redirects=True) as c:
        resp = c.get(pin["url"])
        resp.raise_for_status()
        body = resp.content
    if len(body) > limit:
        raise SeedError(f"seed is {len(body)} bytes, expected about {pin['bytes']}")
    if hashlib.sha256(body).hexdigest() != pin["sha256"]:
        raise SeedError("seed checksum mismatch: the download is corrupt or not the pinned seed")
    try:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tar:
            tar.extractall(lake, filter="data")
    except tarfile.FilterError as e:
        raise SeedError(f"unsafe seed archive: {e}") from e
    return lake
