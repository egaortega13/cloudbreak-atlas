"""The public replay seed still matches its pin. Run: pytest -m live."""

import hashlib

import httpx
import pytest
import yaml

pytestmark = pytest.mark.live


def test_public_seed_matches_pin() -> None:
    pin = yaml.safe_load(open("config/seeds.yaml", encoding="utf8"))["seeds"]["2025-03"]
    body = httpx.get(pin["url"], timeout=120, follow_redirects=True).raise_for_status().content
    assert len(body) == pin["bytes"]
    assert hashlib.sha256(body).hexdigest() == pin["sha256"]
