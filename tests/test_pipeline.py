import json
from pathlib import Path

import geopandas as gpd
import httpx
import pytest
import respx

from floodlens.lake import connect
from floodlens.pipeline import run_hourly
from floodlens.settings import Settings

FIX = Path("tests/fixtures")


def _mock_sources(router: respx.Router, petabencana_status: int = 200) -> None:
    reports = (FIX / "petabencana/reports.json").read_text(encoding="utf8")
    body = {"statusCode": 200, "result": json.loads(reports)}
    router.get(url__startswith="https://data.petabencana.id/reports").mock(
        return_value=httpx.Response(petabencana_status, json=body)
    )
    router.get("https://bpbd.jakarta.go.id/waterlevel").mock(
        return_value=httpx.Response(200, text=(FIX / "bpbd/waterlevel.html").read_text("utf8"))
    )
    router.get("https://www.bmkg.go.id/alerts/nowcast/id").mock(
        return_value=httpx.Response(200, text=(FIX / "bmkg/cap_index.xml").read_text("utf8"))
    )
    router.get(url__regex=r"https://www\.bmkg\.go\.id/alerts/nowcast/id/.+_alert\.xml").mock(
        return_value=httpx.Response(
            200, text=(FIX / "bmkg/cap_alert_CJB20261218006.xml").read_text("utf8")
        )
    )


def _prepare(settings: Settings, gdf: gpd.GeoDataFrame, mp: pytest.MonkeyPatch) -> None:
    static = Path(settings.lake_root) / "static"
    static.mkdir(parents=True)
    gdf.to_parquet(static / "kelurahan.parquet")
    for key in ("EARTHDATA_TOKEN", "GFM_USER", "GFM_PASS"):
        mp.delenv(key, raising=False)


def _sources(out: Path) -> dict[str, dict[str, object]]:
    now = json.loads((out / "now.json").read_text(encoding="utf8"))
    return {s["id"]: s for s in now["sources"]}


def test_hourly_isolates_failures(
    settings: Settings, kelurahan_gdf: gpd.GeoDataFrame, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _prepare(settings, kelurahan_gdf, monkeypatch)
    with respx.mock(assert_all_called=False) as router:
        _mock_sources(router, petabencana_status=500)
        assert run_hourly(settings, tmp_path / "public") == 1
    src = _sources(tmp_path / "public")
    assert src["petabencana_reports"]["stale"] is True
    assert src["bmkg_cap"]["stale"] is False  # later sources still ran and published
    quarantine = Path(settings.lake_root) / "quarantine/petabencana_reports"
    assert any(quarantine.iterdir())


def test_missing_credentials_recorded(
    settings: Settings, kelurahan_gdf: gpd.GeoDataFrame, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _prepare(settings, kelurahan_gdf, monkeypatch)
    with respx.mock(assert_all_called=False) as router:
        _mock_sources(router)
        assert run_hourly(settings, tmp_path / "public") == 0  # config gap, not a failure
    assert _sources(tmp_path / "public")["rain"]["stale"] is True
    con = connect(settings)
    runs = f"{settings.lake_root}/bronze/_runs/source=rain/**/*.parquet"
    row = con.execute(f"select status, error from read_parquet('{runs}')").fetchone()
    assert row == ("failed", "no credentials")
