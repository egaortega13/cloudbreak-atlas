"""Raw vulnerability indicators per kelurahan (PRD §9.6): population, buildings, land cover."""

import math
import os
from pathlib import Path

import duckdb
import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
import rasterio
from rasterio import features
from rasterio.windows import Window, from_bounds

from floodlens.config import load_aoi
from floodlens.settings import Settings

WORLDPOP_URL = (
    "https://data.worldpop.org/GIS/AgeSex_structures/Global_2015_2030/R2025A/2025/IDN/v1/100m/"
    "constrained/idn_{name}_2025_CN_100m_R2025A_v1.tif"
)
UNDER5 = ("t_00", "t_01")
OVER65 = ("t_65", "t_70", "t_75", "t_80", "t_85", "t_90")
# Per-sex totals plus the both-sex age bands the ratios need (WorldPop Global2 R2025A).
WORLDPOP_BANDS = ("T_F", "T_M", *UNDER5, *OVER65)


def zonal_sum(raster: Path, kelurahan: gpd.GeoDataFrame) -> pd.Series:
    """Sum of raster cells whose centre lies in each kelurahan (index `code`); nodata counts 0."""
    with rasterio.open(raster) as src:
        values = src.read(1, masked=True).filled(0).astype("float64")
        kel = kelurahan.to_crs(src.crs)
        index = features.rasterize(
            ((g, i + 1) for i, g in enumerate(kel.geometry)),
            out_shape=values.shape, transform=src.transform, fill=0, dtype="int32",
        )  # fmt: skip
    values[~np.isfinite(values)] = 0
    sums = np.bincount(index.ravel(), weights=values.ravel(), minlength=len(kel) + 1)[1:]
    return pd.Series(sums, index=kel["code"].to_numpy())


def population_indicators(band_paths: dict[str, Path], kelurahan: gpd.GeoDataFrame) -> pd.DataFrame:
    """People per kelurahan: total, by sex, under 5 and 65 and over."""
    s = {name: zonal_sum(path, kelurahan) for name, path in band_paths.items()}
    out = pd.DataFrame(
        {
            "pop": s["T_F"] + s["T_M"],
            "female": s["T_F"],
            "male": s["T_M"],
            "under5": sum(s[b] for b in UNDER5),
            "over65": sum(s[b] for b in OVER65),
        }
    )
    return out.rename_axis("code").reset_index()


def fetch_worldpop_band(name: str, dest: Path) -> Path:
    """Download one national band, keep only the AOI window as a tiled GeoTIFF, delete the rest."""
    out = dest / f"{name}.tif"
    if out.exists():
        return out
    dest.mkdir(parents=True, exist_ok=True)
    national = dest / f"_{name}_national.tif"
    with httpx.stream(
        "GET", WORLDPOP_URL.format(name=name), timeout=600, follow_redirects=True
    ) as r:
        r.raise_for_status()
        with national.open("wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
    try:
        with rasterio.open(national) as src:
            window = (
                from_bounds(*load_aoi(), transform=src.transform).round_offsets().round_lengths()
            )
            profile = src.profile | {
                "height": window.height, "width": window.width,
                "transform": src.window_transform(window),
                "tiled": True, "blockxsize": 256, "blockysize": 256, "compress": "deflate",
            }  # fmt: skip
            data = src.read(1, window=window)
        with rasterio.open(out, "w", **profile) as dst:
            dst.write(data, 1)
    finally:
        os.remove(national)
    return out


OVERTURE = "s3://overturemaps-us-west-2/release/{release}/theme={theme}/type={type}/*"


def fetch_overture(
    con: duckdb.DuckDBPyConnection,
    release: str,
    bbox: tuple[float, float, float, float],
    dest: Path = Path("data/lake/static"),
) -> tuple[Path, Path]:
    """AOI buildings (centroid + footprint area in EPSG:32748) and places (basic category)."""
    con.execute("SET s3_region = 'us-west-2'")
    xmin, ymin, xmax, ymax = bbox
    where = (
        f"bbox.xmin < {xmax} and bbox.xmax > {xmin} and bbox.ymin < {ymax} and bbox.ymax > {ymin}"
    )
    src = OVERTURE.format(release=release, theme="buildings", type="building")
    buildings, places = dest / "overture_buildings.parquet", dest / "overture_places.parquet"
    con.execute(f"""
        copy (
            select id,
                   ST_Area(ST_Transform(geometry, 'OGC:CRS84', 'EPSG:32748', true)) as area_m2,
                   ST_Centroid(geometry) as geometry
            from read_parquet('{src}', hive_partitioning = false) where {where}
        ) to '{buildings}' (format parquet, compression zstd)
    """)
    src = OVERTURE.format(release=release, theme="places", type="place")
    con.execute(f"""
        copy (
            select id, basic_category as category, geometry
            from read_parquet('{src}', hive_partitioning = false) where {where}
        ) to '{places}' (format parquet, compression zstd)
    """)
    return buildings, places


def _per_kelurahan(points: gpd.GeoDataFrame, kelurahan: gpd.GeoDataFrame) -> pd.DataFrame:
    """Points tagged with the `code` of the kelurahan that contains them (others dropped)."""
    joined = gpd.sjoin(points.to_crs(kelurahan.crs), kelurahan[["code", "geometry"]], "inner")
    return pd.DataFrame(joined.drop(columns="geometry"))


def building_indicators(
    buildings: gpd.GeoDataFrame, kelurahan: gpd.GeoDataFrame, small_m2: float
) -> pd.DataFrame:
    """Building count, footprint and share of small buildings (< small_m2) per kelurahan."""
    b = _per_kelurahan(buildings, kelurahan).assign(small=lambda d: d["area_m2"] < small_m2)
    g = b.groupby("code").agg(
        n_buildings=("area_m2", "size"), footprint_m2=("area_m2", "sum"), small=("small", "mean")
    )
    out = g.rename(columns={"small": "small_share"}).reindex(kelurahan["code"], fill_value=0)
    return out.astype(
        {"n_buildings": "int64", "footprint_m2": "float64", "small_share": "float64"}
    ).reset_index()


def facility_counts(
    places: gpd.GeoDataFrame, kelurahan: gpd.GeoDataFrame, categories: dict[str, list[str]]
) -> pd.DataFrame:
    """Number of places per kelurahan whose category is in each facility group."""
    p = _per_kelurahan(places, kelurahan)
    out = pd.DataFrame(index=pd.Index(kelurahan["code"], name="code"))
    for group, cats in categories.items():
        out[group] = p[p["category"].isin(cats)].groupby("code").size()
    return out.fillna(0).astype("int64").reset_index()


WORLDCOVER_URL = (
    "/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    "ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
)
WORLDCOVER = [WORLDCOVER_URL.format(tile=t) for t in ("S09E105", "S06E105")]  # AOI tiles
WORLDCOVER_CLASSES = {
    "cropland_ha": 40, "built_ha": 50, "forest_ha": 10,
    "shrub_ha": 20, "wetland_ha": 90, "mangrove_ha": 95,
}  # fmt: skip


def landcover_ha(worldcover: list[str] | list[Path], kelurahan: gpd.GeoDataFrame) -> pd.DataFrame:
    """Hectares of each WorldCover class per kelurahan (pixel centre inside the kelurahan).

    Pixel area is taken at the kelurahan bbox's mid-latitude: < 0.2 % error across the AOI.
    """
    n = len(kelurahan)
    ha = np.zeros((n + 1, 256))
    for tile in worldcover:
        with rasterio.open(tile) as src:
            kel = kelurahan.to_crs(src.crs)
            bounds = kel.total_bounds
            full = Window(0, 0, src.width, src.height)
            try:
                win = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
                win = win.intersection(full)
            except rasterio.errors.WindowError:
                continue  # tile does not overlap the kelurahan
            lat = math.radians((bounds[1] + bounds[3]) / 2)
            dx, dy = src.res
            cell_ha = dx * 111_320 * math.cos(lat) * dy * 110_574 / 1e4
            shapes = [(g, i + 1) for i, g in enumerate(kel.geometry)]
            for r0 in range(0, int(win.height), 1024):  # row blocks keep memory < 0.5 GB
                w = Window(win.col_off, win.row_off + r0, win.width, min(1024, win.height - r0))
                data = src.read(1, window=w)
                index = features.rasterize(
                    shapes, out_shape=data.shape, transform=src.window_transform(w), fill=0,
                    dtype="int32",
                )  # fmt: skip
                key = index.astype("int64").ravel() * 256 + data.ravel()
                ha += np.bincount(key, minlength=(n + 1) * 256).reshape(n + 1, 256) * cell_ha
    out = pd.DataFrame({col: ha[1:, cls] for col, cls in WORLDCOVER_CLASSES.items()})
    out.insert(0, "code", kelurahan["code"].to_numpy())
    return out


def build_vulnerability_inputs(
    settings: Settings, worldcover: list[str] | list[Path] | None = None
) -> Path:
    """Raw vulnerability indicators per kelurahan -> static/vulnerability_inputs.parquet."""
    from floodlens.process.vulnerability import BPS_CSV, load_vulnerability_method

    method = load_vulnerability_method()
    static = Path(f"{settings.lake_root}/static")
    kel = gpd.read_parquet(static / "kelurahan.parquet")
    bands = {b: static / "worldpop" / f"{b}.tif" for b in WORLDPOP_BANDS}
    parts = [
        population_indicators(bands, kel),
        building_indicators(
            gpd.read_parquet(static / "overture_buildings.parquet"),
            kel,
            method["small_building_m2"],
        ),
        facility_counts(
            gpd.read_parquet(static / "overture_places.parquet"), kel, method["facility_categories"]
        ),
        landcover_ha(worldcover or WORLDCOVER, kel),
    ]
    out = pd.DataFrame(kel[["code", "kabkota", "area_m2"]])
    for part in parts:
        out = out.merge(part, on="code", how="left", validate="1:1")
    # Join on the kab/kota name: three kelurahan carry fallback codes without a Kemendagri prefix.
    bps = pd.read_csv(BPS_CSV, dtype={"kabkota_code": str})
    out = out.merge(bps, on="kabkota", how="left", validate="m:1")
    missing = out.loc[out["poverty_pct"].isna(), "kabkota"].unique()
    if len(missing):
        raise ValueError(f"no BPS row for kab/kota {sorted(missing)}")
    path = static / "vulnerability_inputs.parquet"
    out.to_parquet(path, index=False)
    return path
