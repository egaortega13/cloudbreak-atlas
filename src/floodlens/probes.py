"""Thin network probes used by M0 live tests and the feasibility notebook."""

import html as htmlmod
import re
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


def fetch_bmkg_forecast(adm4: str) -> dict[str, Any]:
    return _get(f"{BMKG}/publik/cuaca/{adm4}").json()  # type: ignore[no-any-return]


def fetch_bmkg_cap_index() -> str:
    return fetch_text(f"{BMKG}/alerts/nowcast/id")


def fetch_bpbd_waterlevel() -> str:
    return fetch_text("https://bpbd.jakarta.go.id/waterlevel")


def _cells(row: str) -> list[str]:
    raw = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.S)
    return [htmlmod.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip() for c in raw]


def parse_bpbd_levels(page: str) -> list[dict[str, Any]]:
    """Rows of the BPBD 'Pintu Air' table: post, time (WIB, HH:MM), level_cm, weather code."""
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
        if m is None and cells[1] not in {"-", ""}:
            continue  # not a level row (e.g. the date form below the table)
        out.append(
            {
                "post": cells[0],
                "time": time,
                "level_cm": int(m.group(1)) if m else None,
                "weather": m.group(2) if m else None,
            }
        )
    return out
