import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from floodlens.validate.truth import TRUTH_COLUMNS, news_codes, truth_table

FIX = Path("tests/fixtures/petabencana")


def _kel() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "code": ["32.75.01.1001", "32.16.01.2001"],
            "name": ["Jatiasih", "Babelan Kota"],
            "kecamatan": ["Jatiasih", "Babelan"],
            "kabkota": ["Kota Bekasi", "Kabupaten Bekasi"],
        },
        geometry=[box(106.3, -6.9, 107.0, -5.9), box(107.0, -6.9, 107.3, -5.9)],
        crs="EPSG:4326",
    )


def _reports() -> list[dict]:  # type: ignore[type-arg]
    return [json.loads((FIX / "archive_bekasi_2025-03.json").read_text(encoding="utf8"))]


def test_reports_to_kelurahan() -> None:
    df = truth_table(_kel(), _reports(), news=None)
    assert list(df.columns) == list(TRUTH_COLUMNS)
    assert set(df.kelurahan_code) <= {"32.75.01.1001", "32.16.01.2001"} and len(df) >= 1
    assert (df.n_reports >= 1).all() and (df.sources == "reports").all()
    assert df.first_seen_at.dt.tz is not None


def test_news_rows_join_reports() -> None:
    news = pd.DataFrame(
        {"kelurahan": ["Babelan Kota"], "kecamatan": ["Babelan"], "kabkota": ["Kabupaten Bekasi"],
         "date": ["2025-03-04"], "source_url": ["https://example.org/a"]}
    )  # fmt: skip
    df = truth_table(_kel(), _reports(), news=news).set_index("kelurahan_code")
    row = df.loc["32.16.01.2001"]
    assert row.n_news == 1 and "news" in row.sources


def test_truth_has_no_personal_fields() -> None:
    assert TRUTH_COLUMNS == (
        "kelurahan_code", "first_seen_at", "n_reports", "n_news", "sources",
    )  # fmt: skip
    df = truth_table(_kel(), _reports(), news=None)
    text = df.to_csv()
    assert "petabencana.id/reports" not in text and "text" not in df.columns


def test_news_csv_unmatched_name_raises() -> None:
    news = pd.DataFrame(
        {"kelurahan": ["Kelurahan Fiktif"], "kecamatan": ["X"], "kabkota": ["Kota Bekasi"],
         "date": ["2025-03-04"], "source_url": ["https://example.org/a"]}
    )  # fmt: skip
    with pytest.raises(ValueError, match="Kelurahan Fiktif"):
        news_codes(news, _kel())
