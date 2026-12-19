"""Thin network probes used by M0 live tests and the feasibility notebook."""

import html as htmlmod
import os
import re
from datetime import datetime
from typing import Any

import httpx

PB = "https://data.petabencana.id"
BMKG = "https://www.bmkg.go.id"
TIMEOUT = 30.0


def _get(url: str, **params: Any) -> httpx.Response:
    r = httpx.get(url, params=params or None, timeout=TIMEOUT, follow_redirects=True)
    r.raise_for_status()
    return r


def fetch_text(url: str) -> str:
    return _get(url).text


def _pb_result(path: str, **params: Any) -> dict[str, Any]:
    body: dict[str, Any] = _get(f"{PB}/{path}", geoformat="geojson", **params).json()
    return body["result"]  # type: ignore[no-any-return]


def fetch_petabencana_reports(admin: str, seconds: int = 604800) -> dict[str, Any]:
    return _pb_result("reports", admin=admin, disaster="flood", timeperiod=seconds)


def fetch_petabencana_archive(admin: str, start: str, end: str) -> dict[str, Any]:
    """Historical reports; start/end are ISO 8601 with offset."""
    return _pb_result("reports/archive", admin=admin, start=start, end=end)


def fetch_petabencana_gauges(admin: str = "ID-JK") -> dict[str, Any]:
    return _pb_result("floodgauges", admin=admin)


def fetch_petabencana_floods(admin: str = "ID-JK", minimum_state: int = 1) -> dict[str, Any]:
    """Flooded areas (RW polygons) with their BPBD-entered flood state; Jakarta only."""
    return _pb_result("floods", admin=admin, minimum_state=minimum_state)


def fetch_petabencana_floods_archive(admin: str, start: str, end: str) -> list[dict[str, Any]]:
    """Max flood state per area over a past window (ISO 8601 with offset)."""
    body = _get(f"{PB}/floods/archive", admin=admin, start=start, end=end).json()
    return body["result"]  # type: ignore[no-any-return]


def fetch_bmkg_forecast(adm4: str) -> dict[str, Any]:
    return _get(f"{BMKG}/publik/cuaca/{adm4}").json()  # type: ignore[no-any-return]


def fetch_bmkg_cap_index() -> str:
    return fetch_text(f"{BMKG}/alerts/nowcast/id")


def fetch_bpbd_waterlevel() -> str:
    # BPBD resets connections from cloud runners; CI reads it through the site's relay
    return fetch_text(os.environ.get("BPBD_URL") or "https://bpbd.jakarta.go.id/waterlevel")


S1_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"


def search_s1_rtc(
    aoi: tuple[float, float, float, float], start: str, end: str, stac_url: str = S1_STAC
) -> list[dict[str, Any]]:
    """Sentinel-1 RTC items over the AOI (needs the `m0` uv group)."""
    from datetime import datetime

    from pystac_client import Client

    collection = "sentinel-1-rtc" if stac_url == S1_STAC else "sentinel-1-grd"
    search = Client.open(stac_url).search(
        collections=[collection], bbox=aoi, datetime=f"{start}/{end}"
    )
    out = []
    for it in search.items():
        p = it.properties
        created = p.get("created")
        out.append(
            {
                "id": it.id,
                "datetime": it.datetime,
                "relative_orbit": p.get("sat:relative_orbit"),
                "orbit_state": p.get("sat:orbit_state"),
                "platform": p.get("platform"),
                "bbox": tuple(it.bbox or ()),
                "geometry": it.geometry,
                "vv_href": it.assets["vv"].href if "vv" in it.assets else None,
                "vh_href": it.assets["vh"].href if "vh" in it.assets else None,
                "created": datetime.fromisoformat(created) if created else None,
            }
        )
    return out


def read_s1_window(
    href: str, aoi: tuple[float, float, float, float], overview: int | None = None
) -> dict[str, Any]:
    """Read the AOI window of one RTC asset; report size, time and peak process memory."""
    import time

    import planetary_computer
    import psutil
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds

    start = time.perf_counter()
    opts = {} if overview is None else {"overview_level": overview}
    with rasterio.open(planetary_computer.sign(href), **opts) as src:
        bounds = transform_bounds("EPSG:4326", src.crs, *aoi)
        window = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
        data = src.read(1, window=window, boundless=True, fill_value=src.nodata)
        res = abs(src.transform.a)
    info = psutil.Process().memory_info()
    return {
        "pixels": int(data.size),
        "resolution_m": float(res),
        "array_mb": round(data.nbytes / 1e6, 1),
        "seconds": round(time.perf_counter() - start, 1),
        "peak_rss_gb": round(getattr(info, "peak_wset", info.rss) / 1e9, 2),
    }


def _cells(row: str) -> list[str]:
    raw = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.S)
    return [htmlmod.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip() for c in raw]


def parse_bpbd_levels(page: str) -> list[dict[str, Any]]:
    """Newest reading per BPBD 'Pintu Air' row: post, time (WIB, HH:MM), level_cm, weather code
    and siaga (BPBD's own status, CSS class siaga1..4 per the page legend). Columns are
    newest-first."""
    out: list[dict[str, Any]] = []
    time: str | None = None
    for row in re.findall(r"<tr.*?</tr>", page, flags=re.S):
        cells = _cells(row)
        if len(cells) < 2:
            continue
        if cells[0] == "Pintu Air":
            time = cells[1]
            continue
        if time is None:
            continue
        m = re.match(r"(-?\d+)\s*cm\s*\(([A-Z]+)\)", cells[1])
        attrs = re.findall(r"<t[dh]([^>]*)>", row)
        siaga = re.search(r"\bsiaga([1-4])\b", attrs[1]) if len(attrs) > 1 else None
        if m is None and cells[1] not in {"-", ""}:
            continue  # not a level row (e.g. the date form below the table)
        out.append(
            {
                "post": cells[0],
                "time": time,
                "level_cm": int(m.group(1)) if m else None,
                "weather": m.group(2) if m else None,
                "siaga": int(siaga.group(1)) if siaga else None,
            }
        )
    return out


CMR_GRANULES = "https://cmr.earthdata.nasa.gov/search/granules.umm_json"


def _utc(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def parse_imerg_granules(body: dict[str, Any]) -> list[dict[str, Any]]:
    """CMR UMM-JSON granules -> period end, first publication (CMR Insert), data URL and
    OPeNDAP URL."""
    rows = []
    for g in body["items"]:
        umm = g["umm"]
        insert = next(d["Date"] for d in umm["ProviderDates"] if d["Type"] == "Insert")
        url = next(u["URL"] for u in umm["RelatedUrls"] if u.get("Type") == "GET DATA")
        opendap = next(
            (u["URL"] for u in umm["RelatedUrls"] if u.get("Subtype") == "OPENDAP DATA"), None
        )
        end = umm["TemporalExtent"]["RangeDateTime"]["EndingDateTime"]
        rows.append({"end": _utc(end), "published": _utc(insert), "url": url, "opendap": opendap})
    return rows


def search_imerg_early(
    page_size: int = 100, start: datetime | None = None, end: datetime | None = None
) -> list[dict[str, Any]]:
    """Newest NASA IMERG Early half-hourly granules (V07), or with start/end every granule
    in that range (paged until exhausted). Listing is anonymous; the data URLs need an
    Earthdata Login token."""
    params: dict[str, Any] = {
        "short_name": "GPM_3IMERGHHE", "version": "07", "sort_key": "-start_date",
        "page_size": page_size,
    }  # fmt: skip
    if start is None or end is None:
        return parse_imerg_granules(_get(CMR_GRANULES, **params).json())
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    params["temporal"] = f"{start:{fmt}},{end:{fmt}}"
    rows: list[dict[str, Any]] = []
    for page in range(1, 1000):
        items = parse_imerg_granules(_get(CMR_GRANULES, page_num=page, **params).json())
        rows += items
        if len(items) < page_size:
            break
    return rows
