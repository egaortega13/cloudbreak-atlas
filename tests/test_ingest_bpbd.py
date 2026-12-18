from pathlib import Path

import pandas as pd

from floodlens.ingest.bpbd import page_date, parse_gauges, siaga_severity

PAGE = Path("tests/fixtures/bpbd/waterlevel.html").read_text(encoding="utf8")
CFG = {
    "Bendung Katulampa": {"lon": 106.8370, "lat": -6.6330, "source": "test"},
    "Waduk Pluit": {"lon": None, "lat": None, "source": "test"},
}


def test_page_date_and_time_to_utc() -> None:
    assert str(page_date(PAGE)) == "2026-12-19"
    df = parse_gauges(PAGE, CFG).set_index("gauge_name")
    assert df.loc["Bendung Katulampa", "observed_at"] == pd.Timestamp("2026-12-18T17:00Z")


def test_siaga_from_page() -> None:
    df = parse_gauges(PAGE, CFG).set_index("gauge_name")
    assert df.loc["Bendung Katulampa", "siaga"] == 4


def test_siaga_severity_inverted() -> None:
    assert siaga_severity(1) == 3
    assert siaga_severity(4) == 0
    assert siaga_severity(None) == 0


def test_negative_level_kept() -> None:
    df = parse_gauges(PAGE, CFG).set_index("gauge_name")
    assert df.loc["Waduk Pluit", "level_cm"] == -185
    assert pd.isna(df.loc["Waduk Pluit", "lon"])


def test_unknown_post_skipped() -> None:
    df = parse_gauges(PAGE, CFG)
    assert set(df.gauge_name) == {"Bendung Katulampa", "Waduk Pluit"}
    assert df.set_index("gauge_name").loc["Bendung Katulampa", "gauge_id"] == "bendung-katulampa"


def test_config_covers_every_fixture_post() -> None:
    from floodlens.ingest.bpbd import load_gauges

    assert len(parse_gauges(PAGE, load_gauges())) == 12
