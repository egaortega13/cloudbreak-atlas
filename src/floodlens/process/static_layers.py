"""Kelurahan static layer: HDX COD-AB polygons, Kemendagri codes and PMTiles."""

import csv
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import geopandas as gpd
import httpx
import pyogrio

from floodlens.config import load_sources
from floodlens.feasibility import (
    bps_kab_to_kemendagri,
    crosswalk,
    name_keys,
    parse_kemendagri_sql,
)
from floodlens.settings import Settings

BPS_KAB = ("3171", "3172", "3173", "3174", "3175", "3201", "3216",
           "3271", "3275", "3276", "3603", "3671", "3674")  # fmt: skip
FUZZY_MIN = 0.85  # below this, spelling variants start to pair different villages
# BPS writes "Cibatok 1", Kemendagri "Cibatok I" (sometimes "Satu"): compare as digits.
_NUMBERS = {"i": "1", "satu": "1", "ii": "2", "dua": "2", "iii": "3", "tiga": "3",
            "iv": "4", "empat": "4"}  # fmt: skip
RAW = Path("data/raw")
OVERRIDES = Path("config/kelurahan_overrides.csv")
PMTILES = Path("dist/static/kelurahan.pmtiles")


def _canon_number(name: str) -> str:
    """Trailing number token (digit, Roman numeral or word) as a digit."""
    head, _, last = name.strip().rpartition(" ")
    return f"{head} {_NUMBERS[last.lower()]}" if head and last.lower() in _NUMBERS else name


def _ratio(a: str, b: str) -> float:
    return max(
        SequenceMatcher(None, x, y).ratio()
        for x in name_keys(_canon_number(a))
        for y in name_keys(_canon_number(b))
    )


def _best(target: str, candidates: dict[str, str]) -> str | None:
    """Code of the unique best fuzzy name match >= FUZZY_MIN, else None."""
    if not name_keys(target):
        return None
    scored = sorted(
        ((_ratio(target, n), c) for c, n in candidates.items() if name_keys(n)), reverse=True
    )
    if not scored or scored[0][0] < FUZZY_MIN:
        return None
    if len(scored) > 1 and scored[1][0] == scored[0][0]:
        return None
    return scored[0][1]


def _fuzzy(row: dict[str, str], kem: dict[str, str]) -> str | None:
    """Fuzzy desa match within the row's kecamatan (exact kecamatan name, else fuzzy)."""
    kab = bps_kab_to_kemendagri(row["bps_kab"])
    kec_names = {c: n for c, n in kem.items() if len(c) == 8 and c[:5] == kab}
    kecs = {c for c, n in kec_names.items() if name_keys(n) & name_keys(row["kecamatan"])}
    if not kecs and (kec := _best(row["kecamatan"], kec_names)):
        kecs = {kec}
    return _best(row["desa"], {c: n for c, n in kem.items() if len(c) == 13 and c[:8] in kecs})


def match_codes(
    rows: list[dict[str, str]], kemendagri: dict[str, str], overrides: dict[str, str]
) -> list[str | None]:
    """Kemendagri code per row: override, exact name, then fuzzy; never one code twice."""
    by_kab: dict[str, dict[str, str]] = defaultdict(dict)
    for c, n in kemendagri.items():
        by_kab[c[:5]][c] = n
    codes: list[str | None] = []
    for r in rows:
        kem = by_kab[bps_kab_to_kemendagri(r["bps_kab"])]
        codes.append(overrides.get(r["bps_code"]) or crosswalk([r], kem)[0] or _fuzzy(r, kem))
    fixed = {overrides[r["bps_code"]] for r in rows if r["bps_code"] in overrides}
    counts = Counter(c for c in codes if c)
    return [
        c if r["bps_code"] in overrides or (c and counts[c] == 1 and c not in fixed) else None
        for r, c in zip(rows, codes, strict=True)
    ]


def build_kelurahan(
    raw: gpd.GeoDataFrame, kemendagri: dict[str, str], overrides: dict[str, str]
) -> gpd.GeoDataFrame:
    df = raw[raw.adm2_srcid.str[2:].isin(BPS_KAB)].reset_index(drop=True)
    rows = [
        {"bps_code": s[2:], "bps_kab": k[2:], "kecamatan": kec, "desa": d}
        for s, k, kec, d in zip(
            df.adm4_srcid, df.adm2_srcid, df.adm3_name, df.adm4_name, strict=True
        )
    ]
    codes = match_codes(rows, kemendagri, overrides)
    geom = df.geometry.make_valid()
    utm = geom.to_crs(32748)
    centroid = utm.centroid.to_crs(4326)
    return gpd.GeoDataFrame(
        {
            "code": [c or f"bps-{r['bps_code']}" for c, r in zip(codes, rows, strict=True)],
            "bps_code": [r["bps_code"] for r in rows],
            "name": df.adm4_name,
            "kecamatan": df.adm3_name,
            "kabkota": df.adm2_name,
            "area_m2": utm.area.round(0),
            "centroid_lon": centroid.x.round(5),
            "centroid_lat": centroid.y.round(5),
        },
        geometry=geom.values,
        crs="EPSG:4326",
    )


def _download(path: Path, url: str) -> Path:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with httpx.stream("GET", url, follow_redirects=True, timeout=600) as r:
            r.raise_for_status()
            with path.open("wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
    return path


def load_overrides(path: Path = OVERRIDES) -> dict[str, str]:
    with path.open(encoding="utf8", newline="") as f:
        return {r["bps_code"]: r["kemendagri_code"] for r in csv.DictReader(f)}


def build_static(settings: Settings) -> gpd.GeoDataFrame:
    sources = load_sources()
    gdb = _download(
        RAW / "boundaries/idn_admin_boundaries.gdb.zip", sources["boundaries"]["download"]
    )
    sql = _download(RAW / "kemendagri/wilayah.sql", sources["kemendagri_codes"]["download"])
    raw = pyogrio.read_dataframe(
        f"zip://{gdb}",
        layer="idn_admin4",
        columns=["adm4_srcid", "adm4_name", "adm3_name", "adm2_srcid", "adm2_name"],
        where=" OR ".join(f"adm2_srcid = 'ID{k}'" for k in BPS_KAB),
    )
    out = build_kelurahan(
        raw, parse_kemendagri_sql(sql.read_text(encoding="utf8")), load_overrides()
    )
    unmatched = out[out.code.str.startswith("bps-")]
    print(
        f"{len(out)} features; matched {1 - len(unmatched) / len(out):.1%}; "
        f"duplicate codes: {out.code.duplicated().sum()}"
    )
    for r in unmatched.itertuples():
        print(f"  unmatched {r.bps_code} | {r.kabkota} | {r.kecamatan} | {r.name}")
    parquet = Path(f"{settings.lake_root}/static/kelurahan.parquet")
    parquet.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(parquet)
    PMTILES.parent.mkdir(parents=True, exist_ok=True)
    PMTILES.unlink(missing_ok=True)
    out[["code", "name", "kabkota", "geometry"]].to_file(
        PMTILES,
        driver="PMTiles",
        layer="kelurahan",
        dataset_options={"MINZOOM": "5", "MAXZOOM": "13"},  # phones open at z < 7,
    )
    return out
