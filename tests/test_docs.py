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
