from pathlib import Path

import duckdb
import pandas as pd
import pytest
from shapely import wkt

from floodlens import probes
from floodlens.ingest import bmkg
from floodlens.ingest.bmkg import parse_cap
from floodlens.settings import Settings

FIX = Path("tests/fixtures/bmkg")
ALERT = (FIX / "cap_alert_CJB20261218006.xml").read_text(encoding="utf8")
INDEX = (FIX / "cap_index.xml").read_text(encoding="utf8")


def test_cap_times_to_utc() -> None:
    df = parse_cap(ALERT)
    assert df.loc[0, "sent_at"] == pd.Timestamp("2026-12-18T16:11Z")
    assert df.loc[0, "expires_at"] == pd.Timestamp("2026-12-18T18:30Z")
    assert df.loc[0, "severity"] == "Moderate"


def test_cap_polygon_lonlat() -> None:
    geom = wkt.loads(parse_cap(ALERT).loc[0, "geometry_wkt"])
    assert geom.geom_type == "MultiPolygon"
    assert geom.geoms[0].exterior.coords[0] == pytest.approx((108.066, -7.642))


def test_cap_outside_aoi_filtered(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    fetched: list[str] = []
    monkeypatch.setattr(probes, "fetch_bmkg_cap_index", lambda: INDEX)
    monkeypatch.setattr(probes, "fetch_text", lambda url: fetched.append(url) or ALERT)
    con = duckdb.connect()
    assert bmkg.ingest(settings, con) == 0
    assert fetched == ["https://www.bmkg.go.id/alerts/nowcast/id/CJB20261218006_alert.xml"]
    glob = f"{settings.lake_root}/bronze/bmkg_warnings/**/*.parquet"
    assert con.execute(f"select count(*) from read_parquet('{glob}')").fetchone() == (0,)
