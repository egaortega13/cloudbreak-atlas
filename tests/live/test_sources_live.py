"""Live checks that each source still returns the fields we rely on. Run: pytest -m live."""

import os
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import httpx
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


def test_s1_rtc_search_returns_items() -> None:
    items = probes.search_s1_rtc((106.30, -6.90, 107.30, -5.90), "2026-11-01", "2026-11-30")
    assert items
    keys = {
        "id",
        "datetime",
        "relative_orbit",
        "orbit_state",
        "platform",
        "bbox",
        "geometry",
        "created",
    }
    assert keys <= items[0].keys()
    assert items[0]["datetime"].tzinfo is not None


def test_s1_rtc_window_read_fits_memory() -> None:
    aoi = (106.30, -6.90, 107.30, -5.90)
    items = probes.search_s1_rtc(aoi, "2026-12-01", "2026-12-19")
    stats = probes.read_s1_window(items[0]["vv_href"], aoi, overview=0)
    assert stats["pixels"] > 1_000_000
    assert stats["peak_rss_gb"] < 2.0


STATIC_TILES = [
    # ESA WorldCover 2021 v200 (3x3 deg tiles named by SW corner; AOI spans both)
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_S09E105_Map.tif",
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_S06E105_Map.tif",
    # JRC Global Surface Water occurrence v1.4 (10x10 deg tile)
    "https://storage.googleapis.com/global-surface-water/downloads2021/occurrence/occurrence_100E_0Nv1_4_2021.tif",
    # FABDEM v1.2 (10x10 deg zip)
    "https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/S10E100-N00E110_FABDEM_V1-2.zip",
    # WorldPop 2025 constrained 100 m, Indonesia
    "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/IDN/v1/100m/constrained/idn_pop_2025_CN_100m_R2025A_v1.tif",
]


@pytest.mark.parametrize("url", STATIC_TILES)
def test_static_layer_downloadable(url: str) -> None:
    import httpx

    r = httpx.head(url, timeout=30, follow_redirects=True)
    assert r.status_code == 200
    assert int(r.headers["content-length"]) > 1_000_000


def test_petabencana_floods_fields() -> None:
    fc = probes.fetch_petabencana_floods("ID-JK")
    assert fc["type"] == "FeatureCollection"
    for f in fc["features"]:
        assert {"area_id", "state", "last_updated"} <= f["properties"].keys()


def test_petabencana_floods_archive_has_2020_event() -> None:
    rows = probes.fetch_petabencana_floods_archive(
        "ID-JK", "2020-01-01T00:00:00+07:00", "2020-01-04T00:00:00+07:00"
    )
    assert len(rows) >= 100
    assert {"area_id", "max_state", "last_updated"} <= rows[0].keys()


def test_imerg_early_is_fresh() -> None:
    """Primary rain source: newest half-hour must be < 12 h old (target ~4 h)."""
    newest = probes.search_imerg_early(page_size=1)[0]
    age_h = (datetime.now(UTC) - newest["end"]).total_seconds() / 3600
    assert age_h < 12, f"IMERG Early is {age_h:.1f} h old"


@pytest.mark.skipif(not os.environ.get("EARTHDATA_TOKEN"), reason="needs EARTHDATA_TOKEN")
def test_imerg_early_download_authorised() -> None:
    url = probes.search_imerg_early(page_size=1)[0]["url"]
    headers = {"Authorization": f"Bearer {os.environ['EARTHDATA_TOKEN']}", "Range": "bytes=0-7"}
    r = httpx.get(url, headers=headers, timeout=60, follow_redirects=True)
    assert r.status_code in (200, 206)
    assert r.content[:8] == b"\x89HDF\r\n\x1a\n"


@pytest.mark.skipif(not os.environ.get("GFM_USER"), reason="needs GFM_USER and GFM_PASS")
def test_gfm_lists_aoi_products_last_30_days() -> None:
    import pandas as pd

    from floodlens.ingest import gfm

    with httpx.Client(timeout=gfm.TIMEOUT) as client:
        headers, _ = gfm._login(client)
        now = pd.Timestamp(datetime.now(UTC))
        products = gfm._products(client, headers, now - pd.Timedelta(days=30), now)
    assert products, "S1D passes over the AOI every ~8-12 days"
    assert {"product_id", "product_time"} <= products[0].keys()


@pytest.mark.skipif(not os.environ.get("EARTHDATA_TOKEN"), reason="needs EARTHDATA_TOKEN")
def test_imerg_opendap_aoi_subset() -> None:
    from floodlens.ingest import imerg

    since = datetime.now(UTC) - imerg.timedelta(hours=10)
    df = imerg.fetch(since, set())
    assert len(df) % 100 == 0 and len(df) > 0  # 10 x 10 AOI cells per half-hour
    assert df.rain_mm.dropna().ge(0).all()
