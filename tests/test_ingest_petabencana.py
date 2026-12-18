import json
from pathlib import Path

import pandas as pd
import pandera.errors
import pytest

from floodlens.ingest.petabencana import parse_reports
from floodlens.schemas import ReportsSchema

FC = json.loads(Path("tests/fixtures/petabencana/reports.json").read_text(encoding="utf8"))
COLS = {"report_id", "observed_at", "lon", "lat", "depth_cm", "source_url"}


def test_parse_reports_columns_exact() -> None:
    df = parse_reports(FC)
    assert set(df.columns) == COLS
    assert len(df) == 3
    assert (
        df.loc[0, "source_url"]
        == "https://petabencana.id/reports/447693dd-f80a-456f-a8af-dab1378244af"
    )
    assert df.loc[0, "depth_cm"] == 57


def test_parse_reports_utc() -> None:
    df = parse_reports(FC)
    assert str(df.observed_at.dtype) == "datetime64[ns, UTC]"
    assert df.loc[0, "observed_at"] == pd.Timestamp("2026-12-14T08:51:29.444Z")


def test_parse_reports_empty_ok() -> None:
    df = parse_reports({"type": "FeatureCollection", "features": []})
    assert len(df) == 0 and set(df.columns) == COLS


def test_schema_rejects_bad_lat() -> None:
    df = parse_reports(FC)
    df.loc[0, "lat"] = 95.0
    with pytest.raises(pandera.errors.SchemaError):
        ReportsSchema.validate(df)
