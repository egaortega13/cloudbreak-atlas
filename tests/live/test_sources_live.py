"""Live checks that each source still returns the fields we rely on. Run: pytest -m live."""

import xml.etree.ElementTree as ET

import pytest

from floodlens import probes

pytestmark = pytest.mark.live
CAP_NS = {"cap": "urn:oasis:names:tc:emergency:cap:1.2"}


def test_petabencana_reports_fields() -> None:
    fc = probes.fetch_petabencana_reports("ID-JK")
    assert fc["type"] == "FeatureCollection"
    for f in fc["features"]:
        assert {"pkey", "created_at", "report_data"} <= f["properties"].keys()
        assert f["geometry"]["type"] == "Point"


def test_petabencana_archive_has_bekasi_2025_event() -> None:
    fc = probes.fetch_petabencana_archive(
        "ID-JB", "2025-03-03T00:00:00+07:00", "2025-03-06T00:00:00+07:00"
    )
    assert len(fc["features"]) >= 1


def test_petabencana_gauges_reachable() -> None:
    fc = probes.fetch_petabencana_gauges("ID-JK")
    assert fc["type"] == "FeatureCollection"


def test_bmkg_forecast_fields() -> None:
    d = probes.fetch_bmkg_forecast("31.71.01.1001")
    assert d["lokasi"]["adm4"] == "31.71.01.1001"
    first = d["data"][0]["cuaca"][0][0]
    assert {"utc_datetime", "weather_desc", "tp"} & first.keys()


def test_bmkg_cap_index_and_alert() -> None:
    root = ET.fromstring(probes.fetch_bmkg_cap_index())
    items = root.findall("./channel/item")
    assert items, "nowcast RSS has no items"
    alert = ET.fromstring(probes.fetch_text(items[0].findtext("link") or ""))
    assert alert.find("cap:info/cap:expires", CAP_NS) is not None
    assert alert.find("cap:info/cap:area/cap:polygon", CAP_NS) is not None


def test_bpbd_waterlevel_rows() -> None:
    rows = probes.parse_bpbd_levels(probes.fetch_bpbd_waterlevel())
    names = {r["post"] for r in rows}
    assert {"Bendung Katulampa", "Pos Depok", "Manggarai BKB"} <= names
