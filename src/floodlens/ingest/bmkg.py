"""BMKG nowcast warnings (CAP 1.2; credit BMKG) -> bronze bmkg_warnings."""

import re
import xml.etree.ElementTree as ET

import duckdb
import pandas as pd
from shapely import wkt
from shapely.geometry import MultiPolygon, Polygon, box

from floodlens import probes
from floodlens.config import load_aoi
from floodlens.lake import write_bronze
from floodlens.schemas import WarningsSchema
from floodlens.settings import Settings

NS = {"cap": "urn:oasis:names:tc:emergency:cap:1.2"}
PROVINCES = ("DKI Jakarta", "Jawa Barat", "Banten")  # the AOI touches only these
COLUMNS = ["warning_id", "event", "severity", "sent_at", "expires_at", "geometry_wkt"]


def _polygon(text: str) -> Polygon:
    """CAP polygon 'lat,lon lat,lon …' -> shapely polygon in lon/lat."""
    pts = [tuple(map(float, p.split(","))) for p in text.split()]
    return Polygon([(lon, lat) for lat, lon in pts])


def parse_cap(xml: str) -> pd.DataFrame:
    root = ET.fromstring(xml)
    info = root.find("cap:info", NS)
    if info is None:
        raise ValueError("CAP alert without <info>")

    def text(el: ET.Element, tag: str) -> str:
        return (el.findtext(f"cap:{tag}", default="", namespaces=NS) or "").strip()

    polys = [_polygon(p.text or "") for p in info.iterfind("cap:area/cap:polygon", NS)]
    df = pd.DataFrame(
        [
            {
                "warning_id": text(root, "identifier"),
                "event": text(info, "event"),
                "severity": text(info, "severity"),
                "sent_at": text(root, "sent"),
                "expires_at": text(info, "expires"),
                "geometry_wkt": MultiPolygon(polys).wkt,
            }
        ],
        columns=COLUMNS,
    )
    for c in ("sent_at", "expires_at"):
        df[c] = pd.to_datetime(df[c], utc=True).astype("datetime64[ns, UTC]")
    return WarningsSchema.validate(df)


def alert_links(index: str) -> list[str]:
    """Alert URLs from the RSS index whose title names an AOI province."""
    items = re.findall(r"<item>.*?</item>", index, flags=re.S)
    out = []
    for item in items:
        title = re.search(r"<title>(.*?)</title>", item, flags=re.S)
        link = re.search(r"<link>(.*?)</link>", item, flags=re.S)
        if title and link and any(p in title.group(1) for p in PROVINCES):
            out.append(link.group(1).strip())
    return out


def ingest(settings: Settings, con: duckdb.DuckDBPyConnection) -> int:
    aoi = box(*load_aoi())
    frames = [parse_cap(probes.fetch_text(u)) for u in alert_links(probes.fetch_bmkg_cap_index())]
    df = pd.concat(frames) if frames else _empty()
    if len(df):
        df = df[[wkt.loads(g).intersects(aoi) for g in df.geometry_wkt]]
    df = WarningsSchema.validate(df.drop_duplicates("warning_id").reset_index(drop=True))
    write_bronze(con, settings, "bmkg_warnings", df)
    return len(df)


def _empty() -> pd.DataFrame:
    df = pd.DataFrame({c: pd.Series(dtype=str) for c in COLUMNS})
    for c in ("sent_at", "expires_at"):
        df[c] = df[c].astype("datetime64[ns, UTC]")
    return df
