"""Raw vulnerability indicators per kelurahan (PRD §9.6): population, buildings, land cover."""

import os
from pathlib import Path

import duckdb
import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
import rasterio
from rasterio import features
from rasterio.windows import from_bounds

from floodlens.config import load_aoi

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
