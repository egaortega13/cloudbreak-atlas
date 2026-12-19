"""NASA GPM IMERG Early (V07, half-hourly) provider for the rainfall adapter.

The granule list is anonymous (CMR). Data comes as an AOI subset from Cloud OPeNDAP
(DAP4 CSV, ~1 KB and ~2 s per half-hour, no extra dependency), which needs an Earthdata
Login bearer token, the authorised "NASA GESDISC DATA ARCHIVE" app and the GES DISC EULA.
Grid (verified 2026-12-19): /Grid/precipitation[time][lon][lat], mm/hr, 0.1 deg cell
centres from -179.95 (lon, 3600) and -89.95 (lat, 1800), _FillValue -9999.9.
"""

import math
import os
import time
from datetime import datetime, timedelta

import httpx
import pandas as pd

from floodlens import probes
from floodlens.config import load_aoi
from floodlens.ingest.rain import MissingCredentials

CELL = 0.1
TIMEOUT = 60.0
RETRIES = 3  # OPeNDAP stalls or a lookup fails on one half-hour; an event replay reads hundreds
RETRY_WAIT_S = 10
PAGE_SIZE = 100  # 50 h of half-hours: covers the 8 h first look-back and any outage


def _token() -> str:
    token = os.environ.get("EARTHDATA_TOKEN")
    if not token:
        raise MissingCredentials("EARTHDATA_TOKEN is not set")
    return token


def aoi_indices(
    bbox: tuple[float, float, float, float],
) -> tuple[tuple[int, int], tuple[int, int]]:
    """Inclusive (lon, lat) grid index ranges of the cells whose centres lie in the bbox."""
    lon_min, lat_min, lon_max, lat_max = bbox
    lon = (
        math.floor(round((lon_min + 180) / CELL, 6)),
        math.ceil(round((lon_max + 180) / CELL, 6)) - 1,
    )
    lat = (
        math.floor(round((lat_min + 90) / CELL, 6)),
        math.ceil(round((lat_max + 90) / CELL, 6)) - 1,
    )
    return lon, lat


def parse_subset(text: str) -> pd.DataFrame:
    """DAP4 CSV of /Grid/lon, /Grid/lat and /Grid/precipitation[0][i] rows (one per lon)
    -> cell_lon, cell_lat, mm_per_h. Fill and negative values become NaN."""
    lines = {k.strip(): v for k, _, v in (ln.partition(",") for ln in text.splitlines()) if v}
    lons = [float(x) for x in lines["/Grid/lon"].split(",")]
    lats = [float(x) for x in lines["/Grid/lat"].split(",")]
    rows = []
    for i, lon in enumerate(lons):
        values = [float(x) for x in lines[f"/Grid/precipitation[0][{i}]"].split(",")]
        for lat, v in zip(lats, values, strict=True):
            rows.append((round(lon, 2), round(lat, 2), v if v >= 0 else math.nan))
    return pd.DataFrame(rows, columns=["cell_lon", "cell_lat", "mm_per_h"])


def _subset(client: httpx.Client, url: str, ce: str) -> str:
    for attempt in range(RETRIES):
        try:
            r = client.get(url, params={"dap4.ce": ce})
            r.raise_for_status()
            return r.text
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else 0
            if attempt == RETRIES - 1 or 400 <= status < 500:
                raise
            time.sleep(RETRY_WAIT_S)
    raise AssertionError("unreachable")


def fetch(since: datetime, known: set[pd.Timestamp], until: datetime | None = None) -> pd.DataFrame:
    """AOI cells for every half-hour that ended after `since` (and by `until`, for an event
    replay) and is not in `known` (rain_mm = mm/h x 0.5)."""
    headers = {"Authorization": f"Bearer {_token()}"}
    (lo0, lo1), (la0, la1) = aoi_indices(load_aoi())
    ce = (
        f"/Grid/precipitation[0][{lo0}:{lo1}][{la0}:{la1}];"
        f"/Grid/lon[{lo0}:{lo1}];/Grid/lat[{la0}:{la1}]"
    )
    frames = []
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers=headers) as client:
        granules = (
            probes.search_imerg_early(page_size=PAGE_SIZE)
            if until is None
            else probes.search_imerg_early(page_size=2000, start=since, end=until)
        )
        for g in granules:
            # CMR ends half-hours at hh:29:59.999 / hh:59:59.999; store the exact boundary.
            end = pd.Timestamp(g["end"]).ceil("min")
            if end <= pd.Timestamp(since) or end in known or not g["opendap"]:
                continue
            df = parse_subset(_subset(client, f"{g['opendap']}.dap.csv", ce))
            frames.append(
                pd.DataFrame(
                    {
                        "obs_start": end - timedelta(minutes=30),
                        "obs_end": end,
                        "cell_lon": df.cell_lon,
                        "cell_lat": df.cell_lat,
                        "rain_mm": df.mm_per_h * 0.5,
                        "provider": "imerg_early",
                    }
                )
            )
    if not frames:
        return pd.DataFrame(
            columns=["obs_start", "obs_end", "cell_lon", "cell_lat", "rain_mm", "provider"]
        )
    return pd.concat(frames, ignore_index=True)
