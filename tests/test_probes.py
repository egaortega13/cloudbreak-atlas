import json
from pathlib import Path

import httpx
import pytest
import respx

from floodlens.probes import fetch_bpbd_waterlevel, parse_bpbd_levels, parse_imerg_granules

FIX = Path(__file__).parent / "fixtures"


def test_parse_bpbd_levels_fixture() -> None:
    rows = parse_bpbd_levels((FIX / "bpbd" / "waterlevel.html").read_text(encoding="utf8"))
    by_post = {r["post"]: r for r in rows}
    assert len(rows) == 12
    assert by_post["Bendung Katulampa"]["level_cm"] == 50
    assert by_post["Waduk Pluit"]["level_cm"] == -185  # below datum, still a level
    assert by_post["Pos Pesanggrahan"]["weather"] == "MT"
    assert by_post["Bendung Katulampa"]["time"] == "00:00"
    assert by_post["Bendung Katulampa"]["siaga"] == 4


def test_parse_bpbd_levels_reads_newest_column_and_siaga_class() -> None:
    html = (
        "<table><tr><td>Pintu Air</td><td>02:00</td><td>01:00</td></tr>"
        '<tr><td>PA. Karet</td><td class="siaga1">720&nbsp;cm (H)</td>'
        '<td class="siaga2">690&nbsp;cm (H)</td></tr></table>'
    )
    assert parse_bpbd_levels(html) == [
        {"post": "PA. Karet", "time": "02:00", "level_cm": 720, "weather": "H", "siaga": 1}
    ]


def test_parse_bpbd_levels_missing_value_is_none() -> None:
    html = (
        "<table><tr><td>Pintu Air</td><td>01:00</td></tr>"
        "<tr><td>Pos Depok</td><td>-</td></tr></table>"
    )
    assert parse_bpbd_levels(html) == [
        {"post": "Pos Depok", "time": "01:00", "level_cm": None, "weather": None, "siaga": None}
    ]


def test_parse_imerg_granules_fixture() -> None:
    body = json.loads(Path("tests/fixtures/imerg/cmr_granules.json").read_text(encoding="utf8"))
    rows = parse_imerg_granules(body)
    assert len(rows) == 3
    first = rows[0]
    assert first["end"].tzinfo is not None and first["end"].minute in (29, 30, 59, 0)
    assert first["published"] > first["end"]
    assert first["url"].startswith("https://data.gesdisc.earthdata.nasa.gov/data/GPM_L3/")
    assert first["url"].endswith(".HDF5")


def test_parse_imerg_granules_has_opendap_url() -> None:
    body = json.loads(Path("tests/fixtures/imerg/cmr_granules.json").read_text(encoding="utf8"))
    url = parse_imerg_granules(body)[0]["opendap"]
    assert url.startswith("https://opendap.earthdata.nasa.gov/collections/")


@respx.mock
def test_fetch_bpbd_waterlevel_uses_relay_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    relay = "https://cloudbreak-atlas.pages.dev/bpbd/waterlevel"
    monkeypatch.setenv("BPBD_URL", relay)
    respx.get(relay).mock(return_value=httpx.Response(200, text="<table></table>"))
    assert fetch_bpbd_waterlevel() == "<table></table>"
