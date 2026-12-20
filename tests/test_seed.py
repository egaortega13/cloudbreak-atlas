"""Public replay seed: build, fetch, verify, extract safely (Review Focus 1-3)."""

import hashlib
import io
import tarfile
from pathlib import Path

import httpx
import pytest
import respx
import yaml

from floodlens.__main__ import main
from floodlens.seed import SeedError, build_seed, fetch_seed

URL = "https://example.test/seed/2025-03.tar.gz"


@pytest.fixture
def lake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A tiny event lake under data/events/2025-03, with the cwd at tmp_path."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "data" / "events" / "2025-03"
    files = {
        "bronze/rain/run_ts=2025-03-03T00/part.parquet": b"rain",
        "bronze/_runs/source=rain/run_ts=2025-03-03T00/part.parquet": b"run",
        "static/kelurahan.parquet": b"kel",
        "gold/kelurahan_status/run_ts=2025-03-03T00/part.parquet": b"gold",
        "sar/x.tif": b"tif",
    }
    for rel, data in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    return root


def _pin(tmp_path: Path, sha: str, size: int) -> Path:
    path = tmp_path / "seeds.yaml"
    path.write_text(
        yaml.safe_dump({"seeds": {"2025-03": {"url": URL, "sha256": sha, "bytes": size}}})
    )
    return path


def _serve(router: respx.MockRouter, body: bytes) -> respx.Route:
    return router.get(URL).mock(return_value=httpx.Response(200, content=body))


def test_build_seed_has_only_bronze_and_static(lake: Path, tmp_path: Path) -> None:
    path, sha = build_seed("2025-03", tmp_path / "out")
    with tarfile.open(path) as tar:
        names = [m.name for m in tar.getmembers() if m.isfile()]
    assert names and all(n.startswith(("bronze/", "static/")) for n in names)
    assert sha == hashlib.sha256(path.read_bytes()).hexdigest()
    assert build_seed("2025-03", tmp_path / "again")[1] == sha  # deterministic


def test_seed_roundtrip(lake: Path, tmp_path: Path) -> None:
    path, sha = build_seed("2025-03", tmp_path / "out")
    src = tmp_path / "src"
    lake.rename(src)
    body = path.read_bytes()
    with respx.mock() as router:
        _serve(router, body)
        out = fetch_seed("2025-03", seeds_path=_pin(tmp_path, sha, len(body)))
    for f in src.rglob("*"):
        rel = f.relative_to(src)
        if f.is_file() and rel.parts[0] in ("bronze", "static"):
            assert (out / rel).read_bytes() == f.read_bytes()
    assert not (out / "gold").exists()


def test_seed_rejects_bad_checksum(lake: Path, tmp_path: Path) -> None:
    path, _ = build_seed("2025-03", tmp_path / "out")
    lake.rename(tmp_path / "src")
    body = path.read_bytes()
    with respx.mock() as router, pytest.raises(SeedError, match="checksum mismatch"):
        _serve(router, body)
        fetch_seed("2025-03", seeds_path=_pin(tmp_path, "0" * 64, len(body)))
    assert not lake.exists()


def test_seed_rejects_path_traversal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo("../evil.txt")
        info.size = 4
        tar.addfile(info, io.BytesIO(b"evil"))
    body = buf.getvalue()
    sha = hashlib.sha256(body).hexdigest()
    with respx.mock() as router, pytest.raises(SeedError):
        _serve(router, body)
        fetch_seed("2025-03", seeds_path=_pin(tmp_path, sha, len(body)))
    assert not (tmp_path / "data" / "events" / "evil.txt").exists()


def test_seed_refuses_existing_lake(lake: Path, tmp_path: Path) -> None:
    with respx.mock(assert_all_called=False) as router:
        route = _serve(router, b"")
        with pytest.raises(SeedError, match="data/events/2025-03"):
            fetch_seed("2025-03", seeds_path=_pin(tmp_path, "0" * 64, 1))
        assert not route.called


@pytest.mark.parametrize("task", ["seed", "build-seed"])
def test_cli_seed_tasks_have_help(task: str) -> None:
    with pytest.raises(SystemExit) as exit_:
        main([task, "--help"])
    assert exit_.value.code == 0
