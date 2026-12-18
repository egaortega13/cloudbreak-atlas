import geopandas as gpd
from shapely.geometry import box

from floodlens.process.static_layers import build_kelurahan, match_codes

PRIOK = {
    "31.72.01": "Tanjung Priok",
    "31.72.01.1001": "Tanjung Priok",
    "31.72.01.1002": "Sunter Agung",
}


def _row(desa: str, bps_code: str = "3175010001", kab: str = "3175", kec: str = "Tanjung Priok"):
    return {"bps_code": bps_code, "bps_kab": kab, "kecamatan": kec, "desa": desa}


def test_fuzzy_matches_spelling_variant() -> None:
    assert match_codes([_row("Tanjung Priuk")], PRIOK, {}) == ["31.72.01.1001"]


def test_number_suffix_matches_word() -> None:
    kem = {
        "32.01.05": "Tenjolaya",
        "32.01.05.2001": "Gunung Bunder Satu",
        "32.01.05.2002": "Gunung Bunder Dua",
    }
    row = _row("Gunung Bunder 1", "3201050001", "3201", "Tenjolaya")
    assert match_codes([row], kem, {}) == ["32.01.05.2001"]


def test_override_wins() -> None:
    assert match_codes([_row("Tanjung Priok")], PRIOK, {"3175010001": "31.72.01.1002"}) == [
        "31.72.01.1002"
    ]


def test_no_code_assigned_twice() -> None:
    rows = [_row("Tanjung Priuk", "3175010001"), _row("Tanjung Priak", "3175010002")]
    assert match_codes(rows, PRIOK, {}) == [None, None]


def _raw() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "adm4_srcid": ["ID3173010001", "ID3173010099", "ID3101010001"],
            "adm4_name": ["Gelora", "Danau Sunter Dll", "Pulau Untung Jawa"],
            "adm3_name": ["Tanah Abang", "Tanah Abang", "Kepulauan Seribu Selatan"],
            "adm2_srcid": ["ID3173", "ID3173", "ID3101"],
            "adm2_name": ["Kota Jakarta Pusat", "Kota Jakarta Pusat", "Kepulauan Seribu"],
        },
        geometry=[
            box(106.80, -6.22, 106.81, -6.21),
            box(106.81, -6.22, 106.82, -6.21),
            box(106.70, -5.97, 106.71, -5.96),
        ],
        crs="EPSG:4326",
    )


KEM_PUSAT = {"31.71.01": "Tanah Abang", "31.71.01.1001": "Gelora"}


def test_unmatched_keeps_bps_code() -> None:
    out = build_kelurahan(_raw(), KEM_PUSAT, {})
    assert out.set_index("bps_code").loc["3173010099", "code"] == "bps-3173010099"
    assert out.set_index("bps_code").loc["3173010001", "code"] == "31.71.01.1001"


def test_build_filters_and_crs() -> None:
    out = build_kelurahan(_raw(), KEM_PUSAT, {})
    assert len(out) == 2 and not out.bps_code.str.startswith("3101").any()
    assert out.crs == "EPSG:4326"
    assert (out.area_m2 > 0).all()
    assert list(out.columns) == [
        "code", "bps_code", "name", "kecamatan", "kabkota",
        "area_m2", "centroid_lon", "centroid_lat", "geometry",
    ]  # fmt: skip


def test_kecamatan_spelling_variant_falls_back_to_fuzzy() -> None:
    kem = {"32.01.32": "Klapanunggal", "32.01.32.2008": "Bojong", "32.01.32.2001": "Leuwikaret"}
    row = _row("Bojong", "3201181008", "3201", "Kelapa Nunggal")
    assert match_codes([row], kem, {}) == ["32.01.32.2008"]


def test_roman_numeral_matches_digit() -> None:
    kem = {"32.01.16": "Cibungbulang", "32.01.16.2004": "Cibatok I", "32.01.16.2012": "Cibatok II"}
    rows = [
        _row("Cibatok 2", "3201040003", "3201", "Cibungbulang"),
        _row("Cibatok 1", "3201040005", "3201", "Cibungbulang"),
    ]
    assert match_codes(rows, kem, {}) == ["32.01.16.2012", "32.01.16.2004"]
