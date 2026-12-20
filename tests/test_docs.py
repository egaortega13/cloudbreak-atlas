"""Launch docs stay consistent: ADR format and index (M4)."""

import re
from pathlib import Path

ADR_DIR = Path("docs/adr")
ADRS = sorted(ADR_DIR.glob("0*.md"))


def test_adrs_have_sections() -> None:
    assert ADRS
    for path in ADRS:
        text = path.read_text(encoding="utf8")
        assert re.search(r"^Status: Accepted \(\d{4}-\d{2}-\d{2}\)$", text, re.M), path
        heads = [text.find(h) for h in ("\n## Context\n", "\n## Decision\n", "\n## Consequences\n")]
        assert -1 not in heads and heads == sorted(heads), path


def test_adr_index_lists_all() -> None:
    index = (ADR_DIR / "README.md").read_text(encoding="utf8")
    for path in ADRS:
        assert f"({path.name})" in index, path.name


def test_adrs_numbered_without_gaps() -> None:
    numbers = [int(p.name[:4]) for p in ADRS]
    assert numbers == list(range(1, len(ADRS) + 1))


README = Path("README.md")
BADGE = "https://img.shields.io/endpoint?url=https://cloudbreak-atlas.pages.dev/badge/data"


def test_readme_links_exist() -> None:
    text = README.read_text(encoding="utf8")
    links = re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text)
    local = [link for link in links if not link.startswith(("http://", "https://", "mailto:"))]
    assert local
    for link in local:
        assert Path(link).exists(), link


def test_readme_has_launch_parts() -> None:
    text = README.read_text(encoding="utf8")
    parts = (BADGE, "docs/media/demo.gif", "```mermaid", "reproduce_event", "docs/adr/README.md")
    for part in parts:
        assert part in text, part


def test_media_under_size_cap() -> None:
    media = list(Path("docs/media").iterdir())
    assert media
    for path in media:
        assert path.stat().st_size <= 4 * 1024 * 1024, path
