"""Flood truth per validation event and kelurahan (PRD §9.4): PetaBencana report archive plus
reviewed BPBD/news kelurahan lists. Output holds codes, times and counts only."""

from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from floodlens import probes
from floodlens.events import load_events
from floodlens.ingest.petabencana import ADMINS, parse_reports
from floodlens.process.static_layers import _best

TRUTH_DIR = Path("docs/validation/truth")
TRUTH_COLUMNS = ("kelurahan_code", "first_seen_at", "n_reports", "n_news", "sources")


def _kab_key(name: str) -> str:
    n = name.lower().replace("kabupaten", "").replace("kab.", "").replace("kota", "")
    return " ".join(n.replace("adm.", "").replace("administrasi", "").split())


def news_codes(news: pd.DataFrame, kelurahan: gpd.GeoDataFrame) -> pd.Series:
    """Kelurahan code per news row, matched by name within its kab/kota (and kecamatan when
    that narrows it). Raises ValueError listing every name it cannot place."""
    codes, missing = [], []
    for r in news.itertuples():
        pool = kelurahan[kelurahan.kabkota.map(_kab_key) == _kab_key(str(r.kabkota))]
        in_kec = pool[pool.kecamatan.str.lower() == str(r.kecamatan).lower()]
        code = _best(str(r.kelurahan), dict(zip(in_kec.code, in_kec.name, strict=True)))
        code = code or _best(str(r.kelurahan), dict(zip(pool.code, pool.name, strict=True)))
        if code is None:
            missing.append(f"{r.kelurahan} ({r.kecamatan}, {r.kabkota})")
        codes.append(code)
    if missing:
        raise ValueError(f"news kelurahan not in the kelurahan layer: {'; '.join(missing)}")
    return pd.Series(codes, index=news.index, name="kelurahan_code")


def truth_table(
    kelurahan: gpd.GeoDataFrame,
    report_collections: list[dict[str, Any]],
    news: pd.DataFrame | None,
) -> pd.DataFrame:
    """One row per kelurahan with any flood evidence. first_seen_at is the first report (UTC);
    news-only kelurahan have none (news dates are too coarse for lead times)."""
    parts = [parse_reports(fc) for fc in report_collections]
    reports = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    rows = pd.DataFrame(columns=["kelurahan_code", "first_seen_at", "n_reports"])
    if not reports.empty:
        pts = gpd.GeoDataFrame(
            reports[["report_id", "observed_at"]].drop_duplicates("report_id"),
            geometry=gpd.points_from_xy(reports.lon, reports.lat),
            crs="EPSG:4326",
        )
        hit = gpd.sjoin(pts, kelurahan[["code", "geometry"]], predicate="within")
        rows = (
            hit.groupby("code")
            .agg(first_seen_at=("observed_at", "min"), n_reports=("report_id", "nunique"))
            .reset_index()
            .rename(columns={"code": "kelurahan_code"})
        )
    out = rows.assign(sources="reports")
    if news is not None and not news.empty:
        n = news.assign(kelurahan_code=news_codes(news, kelurahan))
        n = n.groupby("kelurahan_code").size().rename("n_news").reset_index()
        out = out.merge(n, on="kelurahan_code", how="outer")
        both, news_only = out.sources.notna() & out.n_news.notna(), out.sources.isna()
        out.loc[both, "sources"] = "reports;news"
        out.loc[news_only, "sources"] = "news"
    if "n_news" not in out:
        out["n_news"] = 0
    out["n_reports"] = out.n_reports.fillna(0).astype(int)
    out["n_news"] = out.n_news.fillna(0).astype(int)
    out["first_seen_at"] = pd.to_datetime(out.first_seen_at, utc=True)
    return out[list(TRUTH_COLUMNS)].sort_values("kelurahan_code").reset_index(drop=True)


def build_truth(event_id: str, kelurahan: gpd.GeoDataFrame) -> Path:
    """Fetch the report archive for the event window, add the reviewed news list if there is
    one, and write docs/validation/truth/<event>.csv."""
    event = load_events()[event_id]
    fmt = "%Y-%m-%dT%H:%M:%S+0000"
    start, end = event.window_start.strftime(fmt), event.window_end.strftime(fmt)
    collections = [probes.fetch_petabencana_archive(a, start, end) for a in ADMINS]
    news_path = TRUTH_DIR / f"{event_id}_news.csv"
    news = pd.read_csv(news_path) if news_path.exists() else None
    table = truth_table(kelurahan, collections, news)
    out = TRUTH_DIR / f"{event_id}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out, index=False)
    return out
