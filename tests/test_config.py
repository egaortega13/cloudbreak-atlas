from pathlib import Path

import pytest

from floodlens.config import load_sources

CORE = {
    "petabencana_reports",
    "petabencana_gauges",
    "bmkg_forecast",
    "bmkg_cap",
    "gsmap",
    "gfm",
    "s1_rtc",
    "boundaries",
}


def test_all_sources_have_required_keys() -> None:
    sources = load_sources()
    assert CORE <= sources.keys()
    for src in sources.values():
        assert src["status"] in {"unverified", "verified", "fallback", "blocked"}


def test_missing_key_names_source(tmp_path: Path) -> None:
    cfg = tmp_path / "s.yaml"
    cfg.write_text(
        "sources:\n  demo:\n    url: x\n    access: x\n    latency: x\n    status: verified\n"
    )
    with pytest.raises(ValueError, match="demo"):
        load_sources(cfg)


def test_bad_status_rejected(tmp_path: Path) -> None:
    cfg = tmp_path / "s.yaml"
    cfg.write_text(
        "sources:\n  demo:\n    url: x\n    access: x\n    latency: x\n"
        "    licence: x\n    status: maybe\n"
    )
    with pytest.raises(ValueError, match="demo"):
        load_sources(cfg)
