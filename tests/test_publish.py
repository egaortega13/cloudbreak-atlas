import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import pytest
from lake_seed import seed_lake

from floodlens.lake import connect
from floodlens.process.transform import run_dbt
from floodlens.publish.now import build_now, gauge_worst, satellite_fc, write_public
from floodlens.settings import Settings, load_settings

RUN_TS = datetime(2026, 1, 23, 5, tzinfo=UTC)


@pytest.fixture(scope="module")
def published(
    tmp_path_factory: pytest.TempPathFactory, kelurahan_module: gpd.GeoDataFrame
) -> Iterator[tuple[Settings, Path, dict[str, Any]]]:
    root = tmp_path_factory.mktemp("pub")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("FLOODLENS_LAKE", str(root / "lake"))
        settings = load_settings(RUN_TS)
        seed_lake(settings, kelurahan_module)
        run_dbt(settings)
        out = root / "public"
        write_public(settings, out)
        yield settings, out, json.loads((out / "now.json").read_text(encoding="utf8"))


def test_now_contract_keys(published: tuple[Settings, Path, dict[str, Any]]) -> None:
    settings, _, now = published
    assert set(now) == {"generated_at", "run_ts", "method_version", "sources", "kpis",
                        "kelurahan", "alerts"}  # fmt: skip
    assert now["run_ts"] == "2026-01-23T05:00:00Z"
    assert set(now["kpis"]) == {"kelurahan_flagged", "reports_6h", "rain_3h_max_mm",
                                "gauge_worst", "satellite_last_acquired_at"}  # fmt: skip
    assert {s["id"] for s in now["sources"]} == {
        "rain", "bmkg_cap", "petabencana_reports", "bpbd_gauges", "gfm"
    }  # fmt: skip
    assert now["kelurahan"]["31.71.01.1002"] == [2, 1]
    assert "32.75.01.1001" not in now["kelurahan"]  # [0, 1] is implied
    assert now["kpis"]["reports_6h"] == 1 and now["kpis"]["rain_3h_max_mm"] == 45.0
    report_alerts = [a for a in now["alerts"] if a["kind"] == "report"]
    assert report_alerts[0]["severity"] == 2  # 40 cm is in the 30-70 tier
    con = connect(settings)
    assert build_now(con, settings)["method_version"] == "v0"


def test_gauge_worst_inverted() -> None:
    df = pd.DataFrame(
        {"gauge_name": ["A", "B", "C"], "siaga": pd.array([3, 1, None], dtype="Int64"),
         "level_cm": pd.array([900, 150, 999], dtype="Int64")}
    )  # fmt: skip
    assert gauge_worst(df) == {"name": "B", "siaga": 1, "level_cm": 150}  # Review Focus 1
    assert gauge_worst(df[df.siaga.isna()]) is None


def test_no_satellite_is_null_and_empty_geojson(
    published: tuple[Settings, Path, dict[str, Any]],
) -> None:
    _, out, now = published
    assert now["kpis"]["satellite_last_acquired_at"] is None
    sat = json.loads((out / "satellite.geojson").read_text(encoding="utf8"))
    assert sat == {"type": "FeatureCollection", "features": []}


def test_reports_geojson_has_no_personal_fields(
    published: tuple[Settings, Path, dict[str, Any]],
) -> None:
    _, out, _ = published
    fc = json.loads((out / "reports.geojson").read_text(encoding="utf8"))
    assert len(fc["features"]) == 1
    for f in fc["features"]:
        assert set(f["properties"]) == {"id", "time", "depth_cm", "severity", "url"}


def test_satellite_fc_keeps_only_fresh_passes() -> None:
    run_ts = pd.Timestamp(RUN_TS)
    extent = pd.DataFrame(
        {
            "product_id": ["fresh", "old"],
            "acquired_at": [run_ts - pd.Timedelta(hours=3), run_ts - pd.Timedelta(days=2)],
            "geometry_wkt": ["POLYGON ((106.8 -6.2, 106.81 -6.2, 106.81 -6.19, 106.8 -6.2))"] * 2,
            "run_ts": [run_ts] * 2,
        }
    )
    fc = satellite_fc(extent, RUN_TS, max_age_hours=24)
    assert [f["properties"]["product_id"] for f in fc["features"]] == ["fresh"]
    assert fc["features"][0]["properties"]["time"] == "2026-01-23T02:00:00Z"
    assert fc["features"][0]["geometry"]["type"] == "Polygon"
    assert satellite_fc(None, RUN_TS, 24) == {"type": "FeatureCollection", "features": []}


def test_vulnerability_json_contract(published: tuple[Settings, Path, dict[str, Any]]) -> None:
    _, out, _ = published
    text = (out / "vulnerability.json").read_text(encoding="utf8")
    assert "NaN" not in text
    vuln = json.loads(text)
    assert set(vuln) == {"method_version", "generated_at", "kelurahan"}
    assert vuln["method_version"] == "vulnerability_v1"
    assert vuln["kelurahan"] == {}  # the fixture lake has no vulnerability inputs


def test_vulnerability_rows_rounded_and_null_safe() -> None:
    from floodlens.publish.now import vulnerability_json

    mart = pd.DataFrame(
        {"kelurahan_code": ["k1"], "relative_class": [2], "perka_class": [3],
         "score": [0.68312], "social": [0.7999], "economic": [0.5998], "physical": [0.6663],
         "environmental": [0.4664], "poverty_pct_proxy": [float("nan")]}
    )  # fmt: skip
    out = vulnerability_json(mart)
    assert out["kelurahan"] == {"k1": [2, 3, 0.683, 0.8, 0.6, 0.666, 0.466, None]}
