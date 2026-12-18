import json
from pathlib import Path
from typing import Any

FIX = Path(__file__).parent / "fixtures"
PERSONAL = {"text", "image_url", "username", "title"}


def _personal_keys(node: Any) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if (k in PERSONAL or k.startswith("user")) and v not in (None, ""):
                found.append(k)
            found += _personal_keys(v)
    elif isinstance(node, list):
        for v in node:
            found += _personal_keys(v)
    return found


def test_no_personal_fields_in_fixtures() -> None:
    files = list(FIX.rglob("*.json"))
    assert any("petabencana" in f.parts for f in files), "petabencana fixtures missing"
    for f in files:
        assert _personal_keys(json.loads(f.read_text(encoding="utf8"))) == [], f


def test_fixtures_are_small() -> None:
    for f in FIX.rglob("*"):
        if f.is_file():
            assert f.stat().st_size < 5_000_000, f
