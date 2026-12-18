from datetime import UTC, datetime, timedelta, timezone

import pytest

from floodlens.feasibility import (
    aoi_coverage,
    latency_hours,
    normalize_adm4,
    pass_coverage,
    revisit_stats,
    strip_personal,
)

AOI = (106.30, -6.90, 107.30, -5.90)


@pytest.mark.parametrize("raw", [3171011001, "3171011001", "31.71.01.1001", " 3171011001 "])
def test_normalize_adm4_variants(raw: str | int) -> None:
    assert normalize_adm4(raw) == "31.71.01.1001"


@pytest.mark.parametrize("raw", ["317101", "31.71.01", "abc", ""])
def test_normalize_adm4_rejects_short(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_adm4(raw)


def test_strip_personal_drops_text_image_user() -> None:
    feature = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [106.8, -6.2]},
        "properties": {
            "pkey": "1",
            "created_at": "2026-01-23T05:00:00Z",
            "disaster_type": "flood",
            "report_data": {"flood_depth": 50},
            "tags": {"region_code": "ID-JK"},
            "url": "https://petabencana.id/x",
            "text": "rumah saya kebanjiran",
            "image_url": "https://img/x.jpg",
            "title": "Banjir",
            "partner_code": "x",
            "username": "budi",
        },
    }
    out = strip_personal(feature)
    assert set(out["properties"]) == {
        "pkey",
        "created_at",
        "disaster_type",
        "report_data",
        "tags",
        "url",
    }
    assert out["geometry"] == feature["geometry"]
    assert "text" in feature["properties"]  # input not mutated


def _day(d: int) -> datetime:
    return datetime(2026, 7, 1, 22, 30, tzinfo=UTC) + timedelta(days=d)


def test_revisit_ignores_partial_scenes() -> None:
    stats = revisit_stats([_day(1), _day(4), _day(6)], [1.0, 1.0, 0.3])
    assert stats["n"] == 2
    assert stats["median_gap_days"] == 3.0
    assert stats["max_gap_days"] == 3.0


def test_revisit_same_day_collapses() -> None:
    times = [_day(1), _day(1) + timedelta(seconds=25), _day(7)]
    stats = revisit_stats(times, [0.9, 0.9, 0.9])
    assert stats["n"] == 2
    assert stats["median_gap_days"] == 6.0


def test_latency_mixed_tz() -> None:
    wib = timezone(timedelta(hours=7))
    observed = datetime(2026, 1, 23, 12, 0, tzinfo=wib)  # 05:00 UTC
    available = datetime(2026, 1, 23, 8, 0, tzinfo=UTC)
    assert latency_hours(observed, available) == 3.0


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError):
        latency_hours(datetime(2026, 1, 1), datetime(2026, 1, 1, tzinfo=UTC))
    with pytest.raises(ValueError):
        revisit_stats([datetime(2026, 1, 1)], [1.0])


def test_aoi_coverage_half() -> None:
    assert aoi_coverage((100.0, -10.0, 106.80, 0.0), AOI) == pytest.approx(0.5)


def test_aoi_coverage_disjoint_and_full() -> None:
    assert aoi_coverage((0.0, 0.0, 1.0, 1.0), AOI) == 0.0
    assert aoi_coverage((100.0, -10.0, 110.0, 0.0), AOI) == pytest.approx(1.0)


def _rect(x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def test_pass_coverage_merges_slices() -> None:
    north = _rect(100.0, -6.40, 110.0, 0.0)  # top half of the AOI
    south = _rect(100.0, -10.0, 110.0, -6.40)  # bottom half
    assert pass_coverage([north, south], AOI) == pytest.approx(1.0, abs=0.02)
    assert pass_coverage([north, north], AOI) == pytest.approx(0.5, abs=0.02)
    assert pass_coverage([], AOI) == 0.0


def test_pass_coverage_tilted_footprint() -> None:
    # triangle over the AOI's lower-left half: its bbox would claim 100 %
    tri = [(106.30, -6.90), (107.30, -6.90), (106.30, -5.90), (106.30, -6.90)]
    assert pass_coverage([tri], AOI) == pytest.approx(0.5, abs=0.03)


def test_bps_kab_to_kemendagri_dki_is_reordered() -> None:
    from floodlens.feasibility import bps_kab_to_kemendagri

    assert bps_kab_to_kemendagri("3173") == "31.71"  # Jakarta Pusat
    assert bps_kab_to_kemendagri("3171") == "31.74"  # Jakarta Selatan
    assert bps_kab_to_kemendagri("3175") == "31.72"  # Jakarta Utara
    assert bps_kab_to_kemendagri("3276") == "32.76"  # Depok: same in both systems
    with pytest.raises(ValueError):
        bps_kab_to_kemendagri("3101")  # Kepulauan Seribu is out of scope


def test_parse_kemendagri_sql() -> None:
    from floodlens.feasibility import parse_kemendagri_sql

    sql = (
        "INSERT INTO wilayah VALUES\n('31.71','Kota Adm. Jakarta Pusat'),\n"
        "('31.71.01','Gambir'),\n('31.71.01.1001','Gambir'),\n('31.71.01.1002','Cideng');"
    )
    assert parse_kemendagri_sql(sql) == {
        "31.71": "Kota Adm. Jakarta Pusat",
        "31.71.01": "Gambir",
        "31.71.01.1001": "Gambir",
        "31.71.01.1002": "Cideng",
    }


def test_name_key_tolerates_spacing_case_and_alternates() -> None:
    from floodlens.feasibility import name_keys

    assert name_keys("Pulo Gebang") == {"pulogebang"}
    assert name_keys("PULOGEBANG") == {"pulogebang"}
    assert name_keys("Kel. Cideng") == {"cideng"}
    assert name_keys("Pondok Kelapa / Pd. Kelapa") == {"pondokkelapa", "pdkelapa"}


def test_crosswalk_matches_by_kecamatan_then_desa() -> None:
    from floodlens.feasibility import crosswalk

    kemendagri = {
        "31.71": "Kota Adm. Jakarta Pusat",
        "31.71.06": "Tanah Abang",
        "31.71.06.1001": "Gelora",
        "31.71.06.1002": "Bendungan Hilir",
        "31.71.01": "Gambir",
        "31.71.01.1001": "Gambir",
    }
    rows = [
        {"bps_kab": "3173", "kecamatan": "Tanah Abang", "desa": "Gelora"},
        {"bps_kab": "3173", "kecamatan": "TANAH ABANG", "desa": "Bendungan  Hilir"},
        {"bps_kab": "3173", "kecamatan": "Tanah Abang", "desa": "Atlantis"},
    ]
    codes = crosswalk(rows, kemendagri)
    assert codes == ["31.71.06.1001", "31.71.06.1002", None]


@pytest.mark.parametrize("bps_code", ["3173010001", "ID3173010001", "3201010001"])
def test_normalize_adm4_rejects_bps_codes(bps_code: str) -> None:
    # Kemendagri desa/kelurahan suffixes start with 1 (kelurahan) or 2 (desa); BPS uses 0xxx
    with pytest.raises(ValueError, match="BPS"):
        normalize_adm4(bps_code)
