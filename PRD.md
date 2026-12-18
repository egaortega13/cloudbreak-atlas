# PRD — Banjir Lens Jabodetabek (working name)

> Single source of truth for this project. Update it when a decision changes, and record the change in the [Decision log](#13-decision-log).
> Status: **Approved plan, pre-M0** · Last updated: 2026-12-19

---

## 1. Summary
This is a public, near real-time flood monitor for Jabodetabek (Jakarta, Bogor, Depok, Tangerang, Bekasi), built as a spatial-data-engineering portfolio project. It combines rainfall, river and floodgate water levels, crowd-sourced flood reports and Sentinel-1 satellite radar to show, for each kelurahan/desa:

- where flooding is indicated now;
- how confident the indication is;
- how fresh each data source is.

A reproducible, tested, orchestrated data pipeline sits behind it, and the site stays online and updating while the developer's laptop is off.

## 2. Goals
1. **Research-based.** The method is methodologically sound, with stated assumptions and limitations. It is validated against real past flood events and versioned, so it can be revised and history re-run.
2. **Technically strong.** Orchestration (Airflow), warehousing (DuckDB lakehouse), transformations (dbt), data quality, reproducibility (Docker, uv), tests and CI.
3. **Informative for the public.** Anyone can understand what is happening, where, how sure we are, and how fresh the data is.
4. **Publicly accessible.** A public URL and a clear English README, ready to share on LinkedIn.

## 3. Users and the questions they ask
| User | Main question | What serves them |
|---|---|---|
| Residents and commuters (primary public) | "Is my area flooding, or about to?" | Bahasa Indonesia default, status map, plain labels, data age, mobile-first summary |
| Recruiters and engineers | "Can this person build real data systems?" | README, architecture diagram, ADRs, CI badges, data-quality checks, reproducible `docker compose up` |
| Researchers and GIS people | "Is the method sound, and how well does it work?" | Method tab, validation report, versioned method configs, honest limitations |

The dashboard answers these questions:
- Where is flooding indicated now?
- How sure are we, and why?
- How fresh is each source?
- Is it getting worse (upstream rain, floodgate levels)?
- What happened in past events, and how well did the method catch them?

## 4. Scope
**In scope**
- **Area:** Jabodetabek. The spatial unit is the kelurahan/desa (admin level 4).
- **Hourly multi-source status:** rainfall, BMKG warnings, floodgate and river gauges, and crowd reports.
- **Satellite flood extent:**
  - Copernicus GFM (ready-made);
  - our own Sentinel-1 change detection.
- **Static context layers:**
  - terrain (HAND, low-lying areas);
  - permanent water;
  - land cover;
  - population exposure.
- **Archive and validation:** historical event archive and a validation report.
- **Dashboard:** bilingual (Bahasa Indonesia default, English toggle).

**Non-goals**
- Official warnings. The site carries a clear disclaimer and links to BPBD and BMKG.
- Flood-depth modelling (hydraulic or hydrodynamic simulation).
- Commercial use (several data licences are non-commercial).
- Optical-imagery flood mapping (cloud cover makes it unreliable during floods).
- User accounts, notifications (a stretch goal only) or a backend API.

**Anti-goals (failure even if it "works")**
- An empty map that looks "safe" when there is simply no data.
- Copying official SIAGA labels for our own derived status. Official siaga levels appear only for floodgates, as reported by the source.
- Showing personal data from crowd reports (names, photos, free text). Only location, time, reported depth, and a link to the source.

## 5. Constraints
- **Open-source first.** Open data and open tools. Every paid or proprietary item is flagged.
- **Hardware:** all development and heavy processing runs on one laptop:
  - Ryzen 7 5800H;
  - 16 GB RAM (~14 GB usable);
  - RTX 3060 6 GB;
  - **100 GB disk maximum**.
- **Budget:** IDR 0 target. Hard ceiling IDR 500K–1M, only if clearly more effective.
- **Availability:** the laptop is not always on, so the public site and its hourly updates must not depend on it.
- **Conventions:** see [CLAUDE.md](CLAUDE.md). Ponytail plus standard linters; APEX was dropped (not identifiable).

## 6. Feasibility: satellite flood detection over Jabodetabek
| Factor | Reality | Consequence |
|---|---|---|
| Revisit | Sentinel-1C + 1D (6-day repeat per track since June 2026; S1A retired 29 Jun 2026). Effective revisit over the AOI is estimated at 2–6 days. **M0 measures this.** | Most flood peaks (1–3 days) fall between passes. Satellite data confirms; it is not the real-time signal. |
| Dense urban areas | Double-bounce raises backscatter in flooded streets, so low-backscatter thresholding misses urban floods. | Built-up areas are labelled **"low satellite detectability"**. InSAR-coherence urban detection is a stretch goal. |
| Open and peri-urban areas | Change detection works well (north Bekasi and Tangerang, riverbanks). | This is where the SAR mask is trusted. |
| Paddies and fishponds | Seasonally flooded and easily confused with floods. | ESA WorldCover cropland flag plus a same-season reference. |
| Cloud cover | Rainy-season cloud blocks optical sensors. | Radar only. Optical imagery is not used for detection. |
| Latency | GFM ~5–8 h after acquisition; Planetary Computer RTC hours to days. | Every satellite layer shows "last image: X h ago". |

**How we communicate uncertainty**
- Each kelurahan status comes with a **confidence** (High, Medium or Low), based on:
  - agreement between independent sources;
  - the freshness of each source;
  - the area's satellite-detectability class.

  A "why?" tooltip lists the evidence.
- Every layer and KPI shows its data age. A stale source is shown as **stale**, never hidden.
- If no satellite image exists for the selected time, the map says **"Tidak ada citra satelit baru / No new satellite image"** and shows a hatched pattern, not blank.

## 7. Data sources
M0 live-tests every row and updates this table with verified endpoints, latency and licence.

| Source | Provides | Resolution / frequency / latency | Access | Licence | Role |
|---|---|---|---|---|---|
| **Copernicus GFM** (CEMS Global Flood Monitoring) | Sentinel-1 flood extent, 3-algorithm ensemble; archive 2015– | 20 m; each S1 pass; ~5–8 h | REST API `api.gfm.eodc.eu`, WMS-T | Copernicus free & open | MVP satellite layer; benchmark for our own SAR method |
| **Sentinel-1 RTC** (Microsoft Planetary Computer) | Terrain-corrected backscatter VV/VH | 10 m; S1C+S1D; hours–days | STAC + COG windowed reads | CC BY 4.0 | Input to our own change detection (M2). Fallback: CDSE openEO (free credits) |
| **GSMaP NRT** (JAXA) | Satellite rainfall | 0.1°; hourly; ~4 h | FTP after free registration | Free, attribution | Rain 3 h / 24 h per kelurahan |
| **BMKG** | 3-day forecast per kelurahan (3-hourly); CAP early warnings | Kelurahan; 2×/day; CAP as issued | JSON (`api.bmkg.go.id` / `data.bmkg.go.id`) | Free; BMKG must be credited | Forecast context and warning evidence |
| **PetaBencana.id** | Crowd flood reports (with depth); Jakarta flood gauges | Point; real time | Open API | CC BY-NC 4.0, attribution | Confirmation evidence; validation truth; gauge fallback |
| **BPBD DKI water level** | Floodgate levels and official siaga (Katulampa, Depok, Manggarai, …) | ~hourly | Scrape `bpbd.jakarta.go.id/waterlevel` | **Unclear: flagged** | Upstream gauge evidence |
| **FABDEM** | Bare-earth DEM (buildings and trees removed) | 30 m; static | Tile download | CC BY-NC-SA 4.0 | HAND, low-lying susceptibility |
| **JRC Global Surface Water** | Permanent and seasonal water occurrence | 30 m; static | COG | CC BY 4.0 | Permanent-water mask |
| **ESA WorldCover** | Land cover (built-up, cropland, …) | 10 m; static | COG | CC BY 4.0 | Built-up → "not assessed"; cropland flag |
| **WorldPop** | Population | 100 m; yearly | Download | CC BY 4.0 | Exposure (people in flagged kelurahan) |
| **Admin boundaries (adm4)** | Desa/kelurahan polygons + Kemendagri codes | Static | HDX COD-AB / BIG | **Verify in M0** | Spatial unit; join key to BMKG `adm4` |
| **Protomaps basemap** | OSM vector basemap (dark, desaturated) | Static | Self-hosted PMTiles extract | ODbL | "Map" basemap |
| **EOX Sentinel-2 cloudless** | Cloud-free mosaic | Yearly | WMTS | CC BY-NC-SA 4.0 (2017+) | "Satellite" basemap |
| **Validation truth** | PetaBencana archive, BPBD RT/RW flood lists, BNPB DIBI, GFM archive | Event-level | API / PDF / news | Mixed | Validation only |

Paid or proprietary items: **none required.** An optional custom domain (~IDR 15K/yr for `.my.id`) is the only possible cost.

## 8. Architecture

```
 Sources ──► INGEST (Python CLI tasks, pandera checks) ──► BRONZE raw
                                                          (Parquet / COG, partitioned by date)
                                                                 │
                                                     dbt-duckdb (+ DuckDB spatial)
                                                                 ▼
                                                    SILVER cleaned / conformed (Parquet)
                                                                 ▼
                                   GOLD marts: kelurahan_status_hourly, events, gauge_readings,
                                               rain_kelurahan, sat_passes   (+ method_version)
                                                                 ▼
                                       PUBLISH: compact JSON + PMTiles + flood COGs
                                                                 ▼
                     Cloudflare R2 (data, free 10 GB) ◄── Cloudflare Pages (static web app)

 Two schedulers, one CLI  (python -m floodlens <task>):
   GitHub Actions cron  — hourly: rain, gauges, reports, BMKG, GFM → transform → publish
                        — 6-hourly: new S1 pass? → detect → publish
   Airflow 3 (Docker, LocalExecutor, laptop) — full DAGs, backfills, method re-runs,
                                               validation, static layers
```

| Layer | Choice | Why |
|---|---|---|
| Ingestion | Python package `floodlens` (httpx, pystac-client, rioxarray) exposed as a CLI | One codebase called by both schedulers |
| Storage | Files: Parquet/GeoParquet + COG on laptop disk and R2 | No server to keep alive. Cheap, portable, inspectable |
| Warehouse | DuckDB + spatial extension | Runs inside any job (CI, Actions, Airflow). PostGIS would need an always-on host, which breaks the laptop-off constraint |
| Transformations | dbt-duckdb (staging → intermediate → marts), external Parquet to R2 | Recognisable, tested SQL; lineage docs |
| Orchestration | Airflow 3 in Docker (LocalExecutor, Postgres metadata) for full, backfill and heavy runs; GitHub Actions cron for always-on incremental runs | Airflow shows orchestration depth. Actions keeps it live for free |
| Data quality | pandera at ingest (trust boundary); dbt tests; dbt source freshness → "data age" | Failed checks quarantine a partition instead of publishing it |
| Serving | Static JSON + PMTiles on R2; no backend | Free; survives traffic spikes |
| Frontend hosting | Cloudflare Pages | Free, same provider as R2, simple CORS |
| Containers | docker-compose: Airflow + a worker image with the CLI (the same image CI uses) | Reproducible |

**Serving detail.** Kelurahan boundaries ship as one static PMTiles file. The hourly status is a small JSON keyed by kelurahan code and joined on the client with MapLibre `feature-state`, so tiles are never rebuilt hourly. Charts read small JSON files: a rolling 7-day window, and one file per historical event.

## 9. Analysis method (v1)
Versioned in `config/method/v1.yaml`. Every threshold has a written reason in that file and in `docs/method.md`.

### 9.1 SAR flood mask (M2)
1. Take the new Sentinel-1 RTC VV image over the AOI. Build a reference image: the median of dry-season acquisitions from the same relative orbit.
2. Compute the log-ratio (new / reference). Threshold it with tile-based Otsu on bimodal tiles.
3. Apply masks:
   - HAND < 15 m (keep);
   - JRC permanent water (remove);
   - ESA WorldCover built-up → class **"not assessed / low detectability"**;
   - cropland → **flagged** (possible paddy).
4. Output: a 20 m flood mask (COG) plus a flood fraction per kelurahan.
5. Copernicus GFM runs in parallel as an independent benchmark.

### 9.2 Evidence per kelurahan-hour
| Evidence | Source | Window |
|---|---|---|
| Rain accumulation | GSMaP NRT | 3 h, 24 h |
| Active weather warning | BMKG CAP | current |
| Upstream gauge siaga level | BPBD / PetaBencana gauges | latest reading |
| Crowd flood reports | PetaBencana | last 6 h |
| SAR flood fraction | Own mask + GFM | pass within 24 h |
| Susceptibility (static) | HAND, historical flood frequency | — |

### 9.3 Status and confidence
- **Status:** transparent rules, not ML. Our own vocabulary, deliberately different from official SIAGA levels.

  | Status (ID) | Status (EN) | Meaning |
  |---|---|---|
  | Tidak ada indikasi | No indication | No evidence above thresholds |
  | Waspada hujan | Rain watch | Heavy rain or warning over susceptible ground, no flood evidence yet |
  | Indikasi banjir | Flood indicated | One flood evidence source (gauge breach upstream + susceptibility, or one report, or SAR) |
  | Banjir terkonfirmasi | Flood confirmed | ≥2 independent flood evidence sources agree |

- **Confidence:** High, Medium or Low, from source agreement, source freshness and the detectability class. A tooltip lists the evidence.

### 9.4 Validation
- **Events:** 1 Jan 2020 (Jabodetabek), 20 Feb 2021, 4 Mar 2025 (Bekasi), Jan 2026 (Jakarta).
- **Metrics:**
  - kelurahan-level hit rate, precision and false-alarm rate against BPBD RT/RW lists and PetaBencana reports;
  - CSI and F1 of the SAR mask against GFM in open areas;
  - lead time of "Waspada hujan" before the first report.
- **Output:** `docs/validation/` (report plus metrics table) and the dashboard's Method tab.

### 9.5 Revising the method
- A new method is a new YAML version (`v2.yaml`). Gold marts carry a `method_version` column.
- Airflow's `backfill_method` DAG re-runs chosen events or date ranges. Results sit side by side, so the Compare tab shows v1 against v2 and the validation report shows both.

## 10. Dashboard requirements

### 10.1 Stack
- Vite + React + TypeScript (strict).
- MapLibre GL JS + `pmtiles` + Protomaps dark basemap (desaturated).
- terra-draw for drawing the AOI.
- Apache ECharts for charts and the time scrubber.
- i18n through two plain JSON dictionaries (`id.json`, `en.json`) and no library. Bahasa Indonesia is the default; the choice is remembered in localStorage.
- **No 3D panel.** The centre stays 100% 2D. Jabodetabek's flood zones are flat (0–20 m), so 3D terrain adds little signal and costs mobile space and GPU. A HAND / low-lying layer replaces it. A pitch-and-hillshade toggle is a stretch goal.

### 10.2 Tabs
`Sekarang / Now` · `Riwayat / History` · `Bandingkan / Compare` · `Metode / Method`

This changes the original four tabs. "Overview" and "Real-Time" were merged because they would be redundant for a public audience. "Method" was added because it carries the research credibility.

### 10.3 Layout (desktop ≥ 1280 px)
```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ Banjir Lens   [Sekarang][Riwayat][Bandingkan][Metode]   KPI KPI KPI KPI KPI  ID|EN│
├──────────────┬────────────────────────────────────────────┬──────────────────────┤
│ ALERT FEED   │                                  Map|Satellite│ AREA: A–B–C–D        │
│ ┌──────────┐ │                                            │ rain bars + gauge    │
│ │title  ▣  │ │        2D MAP (hero)                       │ lines (multi-series) │
│ │time coord│ │   kelurahan status fill, flood extent,     │──────────────────────│
│ │source    │ │   gauges, reports, AOI (dashed cyan)       │ [Affected area|Rain/ │
│ └──────────┘ │                                     [+][-] │  Gauges] Filter by ▾ │
│ ┌──────────┐ │ legend + per-layer data age · confidence   │ chart                │
│ ...          │ disclaimer · attribution                   │                      │
├──────────────┴────────────────────────────────────────────┴──────────────────────┤
│ TIMELINE SCRUBBER  ◄ ──●───────────── hourly, 7 days ── ▲ satellite-pass ticks ► │
└──────────────────────────────────────────────────────────────────────────────────┘
```
- **Top-bar KPIs** (number + two-line label):
  - kelurahan with flood indication;
  - reports in the last 6 h;
  - max rain over 3 h (mm);
  - highest floodgate level;
  - satellite image age.

  The KPIs react to the selected AOI.
- **Left rail:** compact alert cards with a short title, a grid of time, coordinates and source, and a right-aligned severity badge. Cards cover gauge siaga breaches, confirmed reports and new satellite detections.
- **Centre:** the map. It has:
  - a `Map | Satellite` toggle (top right) and minimal zoom controls;
  - a floating legend with per-layer timestamps;
  - the AOI as a dashed cyan outline with corner handles labelled A–B–C–D. The AOI is drawn by the user or picked from kota/kecamatan; the default is all of Jabodetabek.
- **Right rail:**
  - a multi-series chart for the AOI (hourly rain bars plus gauge level lines with siaga reference lines);
  - a second block with pill tabs `Affected area | Rain / Gauges` and a `Filter by` dropdown (kota, source);
  - the timeline scrubber at the bottom, stepping hourly through 7 days (Now) or through event days (History), with ticks at satellite passes.
- **Interaction:**
  - the selected feature gets a concentric ring marker and a translucent dark popover of icon + label + value pairs (status, confidence, depth or level, coordinates, elevation/HAND, data age);
  - clicking an alert card flies the map to it and opens its popover (linked highlighting).

### 10.4 Responsive behaviour
| Width | Behaviour |
|---|---|
| ≥ 1280 px | Three columns as above |
| 768–1279 px | Left rail becomes a drawer opened from a bell button with a count badge. Right rail becomes a collapsible bottom panel. Scrubber stays |
| < 768 px | Full-screen map. Top: a "situation now" summary card and a horizontally scrollable KPI strip. Bottom sheet with tabs Alerts / Area / Timeline; the scrubber sits above the sheet. Touch targets ≥ 44 px |

### 10.5 Visual rules
- **Chrome:** dark neutral surfaces `#0b0f14`–`#151b23`, hairline borders, muted grey micro-labels (uppercase or dimmed), crisp white headline numbers, tabular numerals for all figures, coordinates and timestamps.
- **Basemaps:** desaturated, so overlays dominate.
- **Hazard ramp:** a sequential blue → cyan → yellow → orange → red ramp, used **only** for hazard, intensity, status and severity. Never decoration. No rainbow palettes and no radial gauges. Warm and red accents are reserved for confirmed floods and active breaches. The palette is checked for colour-vision deficiency with the `dataviz` skill.
- **Always visible:**
  - data-age chips per source;
  - the confidence legend;
  - the disclaimer ("Bukan peringatan resmi / Not an official warning", with links to BPBD DKI and BMKG);
  - attributions (PetaBencana, BMKG, Copernicus, JAXA, OSM, EOX).
- **Accessibility:** WCAG AA contrast, keyboard-reachable controls, status never conveyed by colour alone (icon + text label).

## 11. Repository, development, testing and CI
```
PRD.md  CLAUDE.md  README.md  docker-compose.yml  pyproject.toml (uv)
src/floodlens/{ingest,process,publish}/  cli.py
tests/                      pytest; fixtures = tiny clipped rasters / JSON
dbt/                        models/{staging,intermediate,marts}, tests, sources.yml (freshness)
airflow/dags/               hourly, satellite, backfill_method, validate, static_layers
config/method/v1.yaml       config/sources.yaml
web/                        Vite app; vitest; Playwright smoke
docs/                       method.md, validation/, adr/
.github/workflows/          ci.yml, hourly.yml, satellite.yml, deploy-web.yml
```
- **Local dev:**
  - `uv sync`;
  - `docker compose up` (Airflow at http://localhost:8080);
  - `pnpm --dir web dev`.
- **Secrets:** `.env` (git-ignored) locally; GitHub secrets in CI. They cover R2 keys, JAXA FTP and GFM.
- **CI on every PR:**
  - ruff, mypy, pytest;
  - sqlfluff, then `dbt build` on fixture data (DuckDB in-memory);
  - eslint, vitest, then `vite build` and a Playwright smoke test (the map renders; the "no satellite image" state appears).
- **Laptop budget:**
  - **Disk (≤ 100 GB):**
    - Docker images: ~10 GB.
    - SAR AOI subsets: ≤ 30 GB. Stored as int16 dB COGs at 20 m, ~40 MB/scene; never full scenes.
    - DEM/HAND/masks: ~3 GB.
    - Other bronze data: ~5 GB.
    - About 50 GB stays free. A retention task prunes old bronze SAR outside the validation windows.
  - **RAM:** WSL2/Docker capped at 8 GB. Rasters processed in 2048 px windows (rioxarray/dask). Airflow LocalExecutor (no Celery/Redis).
  - **GPU:** unused until the stretch ML model.

## 12. Milestones
| # | Milestone | Contents | Done when |
|---|---|---|---|
| M0 | Feasibility spike (~1 week) | Live-test every source in §7; measure the actual 2026 Sentinel-1 revisit over the AOI; confirm licences (BPBD feed, boundaries); check that adm4 codes match BMKG | A notebook is committed, and §7 is updated with verified endpoints, latency and licences |
| M1 | MVP | Repo scaffold + CI; hourly GitHub Actions job (rain, gauges, reports, BMKG, GFM → bronze/silver/gold → R2); bilingual "Sekarang" dashboard on Cloudflare Pages with status map, data-age chips, disclaimer; README | The public URL updates hourly for 7 consecutive days with the laptop off, and CI is green |
| M2 | Own SAR method + validation | Airflow docker-compose stack; v1 change detection; backfill of the 4 validation events; validation report | The metrics table is in `docs/validation/`, and the Method tab is live |
| M3 | Full dashboard | AOI draw, right-rail charts, scrubber, linked highlighting, History and Compare tabs, tablet and mobile layouts | Playwright passes at 375 / 820 / 1440 px, and the impeccable critique fixes are applied |
| M4 | Launch polish | Architecture diagram, ADRs, data-quality badge, LinkedIn-ready README with GIF | An outside reader runs `docker compose up` and reproduces one event backfill from the README alone |
| Stretch | — | Urban InSAR-coherence detection; U-Net on Sen1Floods11 (RTX 3060); 3D pitch/hillshade toggle; Telegram alert bot | Only started after M4 |

## 13. Risks and trade-offs
| Risk | Mitigation |
|---|---|
| GitHub Actions disables scheduled jobs after 60 days without repo activity; cron runs start 5–30 min late | Keepalive step; hourly cadence tolerates the delay |
| The scraped BPBD feed changes or its licence is unclear | Parser test with a saved fixture; PetaBencana gauges as fallback; shown as "stale", never hidden |
| Planetary Computer access or latency changes | CDSE openEO fallback; GFM always covers the satellite layer |
| GSMaP NRT files are deleted after ~3 days | Ingest hourly; keep our own bronze copy clipped to the AOI |
| Non-commercial licences (PetaBencana, FABDEM, EOX) | Fine for a non-commercial portfolio; licence table in the README |
| The site is mistaken for an official warning | Own status vocabulary; persistent disclaimer; links to BPBD and BMKG |
| Laptop RAM and disk limits | Windowed processing; 8 GB Docker cap; retention task; disk-budget check in the `static_layers` DAG |
| R2 free tier (10 GB storage, 10M reads/month) | Small JSON; PMTiles range reads; no full rasters published; monitor usage |
| Scope creep | Ponytail rules; stretch items only after M4 |

**Trade-offs accepted**
- Airflow does not run 24/7 in public. GitHub Actions does the always-on part and calls the same CLI. The README states this honestly.
- Rule-based status, not ML: explainable and easy to validate, but less adaptive.
- The kelurahan is the spatial unit: readable for the public, but coarse for small local floods.

## 14. Open questions
- Final project name and an optional custom domain (otherwise the free `*.pages.dev`).
- Boundary dataset licence, and whether its adm4 codes match BMKG's `adm4` codes (M0).
- The exact BMKG endpoint (`api.bmkg.go.id/publik/prakiraan-cuaca` or `bmkg.go.id/publik/cuaca`) (M0).
- GFM API authentication and rate limits (M0).

## 15. Decision log
| Date | Decision | Reason |
|---|---|---|
| 2026-12-19 | Multi-source monitor; satellite confirms and archives | S1 revisit (2–6 d) is longer than typical flood duration (1–3 d); urban double bounce |
| 2026-12-19 | GitHub Actions for always-on runs; Airflow on the laptop for full, backfill and heavy runs | IDR 0 cost; laptop not always on |
| 2026-12-19 | Bilingual, Bahasa Indonesia default | Residents are the main public audience; recruiters need English |
| 2026-12-19 | APEX dropped; Ponytail + ruff/mypy/ESLint/Prettier/sqlfluff | APEX could not be identified |
| 2026-12-19 | DuckDB + dbt lakehouse instead of PostGIS | No always-on server available |
| 2026-12-19 | 2D-only centre map; tabs Now / History / Compare / Method | Flat terrain; public clarity; research credibility |
