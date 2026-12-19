"""pandera schemas: the trust boundary for every external response (CLAUDE.md)."""

import pandera.pandas as pa

from floodlens.config import load_aoi, load_kabkota_codes

MARGIN = 0.5  # degrees around the AOI; anything further out is a parsing error
LON_MIN, LAT_MIN, LON_MAX, LAT_MAX = load_aoi()
UTC = "datetime64[ns, UTC]"


def lon_col() -> pa.Column:
    return pa.Column(float, pa.Check.in_range(LON_MIN - MARGIN, LON_MAX + MARGIN))


def lat_col() -> pa.Column:
    return pa.Column(float, pa.Check.in_range(LAT_MIN - MARGIN, LAT_MAX + MARGIN))


ReportsSchema = pa.DataFrameSchema(
    {
        "report_id": pa.Column(str, unique=True),
        "observed_at": pa.Column(UTC),
        "lon": lon_col(),
        "lat": lat_col(),
        "depth_cm": pa.Column("Int64", pa.Check.in_range(0, 500), nullable=True),
        "source_url": pa.Column(str, pa.Check.str_startswith("https://petabencana.id/reports/")),
    },
    strict=True,
)


GaugesSchema = pa.DataFrameSchema(
    {
        "gauge_id": pa.Column(str, unique=True),
        "gauge_name": pa.Column(str),
        "observed_at": pa.Column(UTC),
        "lon": pa.Column(
            float, pa.Check.in_range(LON_MIN - MARGIN, LON_MAX + MARGIN), nullable=True
        ),
        "lat": pa.Column(
            float, pa.Check.in_range(LAT_MIN - MARGIN, LAT_MAX + MARGIN), nullable=True
        ),
        "level_cm": pa.Column("Int64", pa.Check.in_range(-1000, 2000), nullable=True),
        "siaga": pa.Column("Int64", pa.Check.isin([1, 2, 3, 4]), nullable=True),
    },
    strict=True,
)


WarningsSchema = pa.DataFrameSchema(
    {
        "warning_id": pa.Column(str, unique=True),
        "event": pa.Column(str),
        "severity": pa.Column(str),
        "sent_at": pa.Column(UTC),
        "expires_at": pa.Column(UTC),
        "geometry_wkt": pa.Column(str, pa.Check.str_startswith("MULTIPOLYGON")),
    },
    strict=True,
)


GfmKelurahanSchema = pa.DataFrameSchema(
    {
        "product_id": pa.Column(str),
        "kelurahan_code": pa.Column(str),
        "acquired_at": pa.Column(UTC),
        "observed_m2": pa.Column(float, pa.Check.gt(0)),
        "flooded_m2": pa.Column(float, pa.Check.ge(0)),
        "flood_fraction": pa.Column(float, pa.Check.in_range(0, 1)),
    },
    strict=True,
    unique=["product_id", "kelurahan_code"],
)


GfmExtentSchema = pa.DataFrameSchema(
    {
        "product_id": pa.Column(str),
        "acquired_at": pa.Column(UTC),
        "geometry_wkt": pa.Column(str, pa.Check.str_startswith("POLYGON")),
    },
    strict=True,
)


def _source(prefix: str = "https://") -> pa.Column:
    return pa.Column(str, pa.Check.str_startswith(prefix))


BpsKabkotaSchema = pa.DataFrameSchema(
    {
        "kabkota_code": pa.Column(str, pa.Check.isin(load_kabkota_codes()), unique=True),
        "kabkota": pa.Column(str),
        "poverty_pct": pa.Column(float, pa.Check.in_range(0, 100)),
        "poverty_year": pa.Column(int),
        "poverty_source": _source(),
        "pdrb_idr": pa.Column(float, pa.Check.gt(0), coerce=True),
        "pdrb_year": pa.Column(int),
        "pdrb_source": _source(),
        "disability_pct": pa.Column(float, pa.Check.in_range(0, 100)),
        "disability_year": pa.Column(int),
        "disability_source": _source(),
    },
    strict=True,
)


SarKelurahanSchema = pa.DataFrameSchema(
    {
        "pass_time": pa.Column(UTC),
        "method": pa.Column(str, pa.Check.isin(["otsu", "unet", "gfm"])),
        "kelurahan_code": pa.Column(str),
        "observed_m2": pa.Column(float, pa.Check.gt(0)),
        "flooded_m2": pa.Column(float, pa.Check.ge(0)),
        "cropland_flooded_m2": pa.Column(float, pa.Check.ge(0)),
        "open_m2": pa.Column(float, pa.Check.ge(0)),
        "observed_share": pa.Column(float, pa.Check.in_range(0, 1.0001)),
        "flood_fraction": pa.Column(float, pa.Check.in_range(0, 1)),
    },
    strict=True,
    unique=["pass_time", "method", "kelurahan_code"],
)
