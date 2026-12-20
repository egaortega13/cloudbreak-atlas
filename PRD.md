# PRD — Cloudbreak Atlas

> Single source of truth for this project. Update it when a decision changes, and record the change in the [Decision log](#15-decision-log).
> Status: **M3 in progress**; M1.5 and M2 done · Last updated: 2026-12-19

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
  - population exposure;
  - **flood vulnerability per kelurahan** (Perka BNPB 2/2012, §9.6), static, refreshed yearly.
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
| Revisit | **Measured in M0 (24 Jun–19 Dec 2026):** only **Sentinel-1D** images the AOI (S1A retired 29 Jun 2026; no S1C coverage here), on 3 tracks: ascending 98 at ~18:14 WIB (full AOI), descending 47 at ~05:33 WIB (full AOI), and descending 149 (7 % edge). **A full-AOI image arrives every 8 days at the median, 12 at most.** | Most flood peaks (1–3 days) fall between passes. Satellite data confirms; it is not the real-time signal. |
| Dense urban areas | Double-bounce raises backscatter in flooded streets, so low-backscatter thresholding misses urban floods. | Built-up areas are labelled **"low satellite detectability"**. InSAR-coherence urban detection is a stretch goal. |
| Open and peri-urban areas | Change detection works well (north Bekasi and Tangerang, riverbanks). | This is where the SAR mask is trusted. |
| Paddies and fishponds | Seasonally flooded and easily confused with floods. | ESA WorldCover cropland flag plus a same-season reference. |
| Cloud cover | Rainy-season cloud blocks optical sensors. | Radar only. Optical imagery is not used for detection. |
| Latency | GRD on CDSE: median **3.6 h** after acquisition (p90 6.3 h, measured). GFM ~5–8 h (stated by provider; not yet tested). | Every satellite layer shows "last image: X h ago". |
| Processing cost | One VV slice over the AOI at 20 m: 30.8 M px, ~2 min download, **0.47 GB peak RAM** (measured). | Fits the laptop easily; only AOI windows are stored. |

**How we communicate uncertainty**
- Each kelurahan status comes with a **confidence** (High, Medium or Low), based on:
  - agreement between independent sources;
  - the freshness of each source;
  - the area's satellite-detectability class.

  A "why?" tooltip lists the evidence.
- Every layer and KPI shows its data age. A stale source is shown as **stale**, never hidden.
- If no satellite image exists for the selected time, the map says **"Tidak ada citra satelit baru / No new satellite image"** and shows a hatched pattern, not blank.

## 7. Data sources
Verified live in M0 (2026-12-19). Endpoints, field names and fixtures: [docs/m0/sources.md](docs/m0/sources.md). Live checks: `uv run pytest -m live tests/live`. Run log: [notebooks/m0_feasibility.ipynb](notebooks/m0_feasibility.ipynb).
Status: ✅ verified · ⚠ works with a caveat · ⛔ blocked (needs an account; deferred to M1).

| Source | Provides | Resolution / frequency / latency (measured) | Access (verified) | Licence | Role | Status |
|---|---|---|---|---|---|---|
| **Copernicus GFM** | Sentinel-1 flood extent, 3-algorithm ensemble; archive 2015– | 20 m (EPSG:4326 GeoTIFF, 0 dry / 1 flood / 255 no data, plus an exclusion layer); each S1 pass (2 frames per pass over the AOI) | REST API `api.gfm.eodc.eu/v2`: login → AOI products → **per-scene** zip (`/download/scene-product/{scene}/{aoi}`, ~23 MB, one GeoTIFF set per 300 km Equi7 tile). The per-product download holds only one tile | Copernicus free & open | MVP satellite layer; benchmark for our own SAR method | ✅ (M1, 2026-12-19) |
| **Sentinel-1 RTC** (Planetary Computer) | Terrain-corrected backscatter VV/VH | 10 m (20 m overview); **S1D only, full-AOI every 8 d median / 12 d max**; same latest scene as CDSE | STAC `planetarycomputer.microsoft.com/api/stac/v1`, collection `sentinel-1-rtc`; signed COG windowed reads | CC BY 4.0 | Input to our own SAR method (M2). Cross-check / fallback: CDSE STAC `sentinel-1-grd` (anonymous, rate-limited; GRD published median 3.6 h after acquisition) | ✅ |
| **NASA GPM IMERG Early** (V07, `GPM_3IMERGHHE`) | Satellite rainfall, the **primary** rain source | 0.1°; half-hourly; **4.6 h median, 4.9 h max** after the half-hour ends (100 granules, 16–18 Dec 2026) | Granule list: CMR `cmr.earthdata.nasa.gov/search/granules.umm_json` (anonymous). Data: **Cloud OPeNDAP AOI subset as DAP4 CSV** (10 × 10 cells, ~1 KB, ~2 s per half-hour) with an Earthdata Login token, the authorised "NASA GESDISC DATA ARCHIVE" app and the accepted GES DISC EULA. Half-hours are **published out of order** (gaps fill in later) | NASA open data; cite GES DISC | Rain 3 h / 24 h per kelurahan, through the rainfall adapter (§8) | ✅ (M1, 2026-12-19) |
| **GSMaP NRT** (JAXA) | Satellite rainfall | 0.1°; hourly; ~4 h (provider figure) | FTP `hokusai.eorc.jaxa.jp`: **suspended since 2026-11-18** after unauthorized access; no restart date (status page `earth.jaxa.jp/service-status`, 2026-12-09) | Free, attribution | Not used. Could return as a second provider behind the adapter | ⛔ |
| **GSMaP via JAXA Earth API** | GSMaP hourly (standard, gauge-adjusted) and NRT daily COGs | STAC `data.earth.jaxa.jp/stac/cog/v1`; hourly product is the multi-day-latency *standard* run; **both feeds stopped at 2026-11-15 / 11-17** | Anonymous STAC + COG | JAXA, "proprietary" with attribution | Not used (not near real time, and stalled) | ⛔ |
| **GSMaP via G-Portal** | GSMaP NRT hourly | Portal is up ("available as usual"), but its GSMaP NRT feed is untested | SFTP after G-Portal registration | JAXA terms | Not used; check only if IMERG fails | — untested |
| **BMKG forecast** | 3-day weather category per kelurahan, 3-hourly | 18 steps; issued 2×/day; **no rainfall amount** | JSON `www.bmkg.go.id/publik/cuaca/{adm4}` (Kemendagri code; the old `api.bmkg.go.id` URL redirects here) | Free; BMKG must be credited | **Context only**, never a rain input | ✅ |
| **BMKG nowcast (CAP)** | Heavy-rain / thunderstorm warnings with polygons | As issued, valid ~2 h | RSS `www.bmkg.go.id/alerts/nowcast/id` → CAP 1.2 XML per alert (`<polygon>` as "lat,lon …", times `+07:00`) | Free; BMKG must be credited | Warning evidence (spatial match to kelurahan) | ✅ |
| **PetaBencana.id reports** | Crowd flood reports with depth (cm) | Point; real time; sparse (3 in ID-JK over 7 days in Dec 2026) | `data.petabencana.id/reports?admin=&disaster=flood&timeperiod=&geoformat=geojson`; `/reports/archive` for history (28 reports for the Mar 2025 Bekasi flood) | CC BY-NC 4.0, attribution | Confirmation evidence; validation truth | ✅ |
| **BPBD DKI water level** | Levels (cm) at 12 floodgates and river posts (Katulampa, Depok, Manggarai, …), weather code | Hourly, WIB | HTML table `bpbd.jakarta.go.id/waterlevel` (parsed by `parse_bpbd_levels`); the site resets connections from GitHub runners, so CI reads it through the relay `cloudbreak-atlas.pages.dev/bpbd/waterlevel` (Pages Function, fixed URL, 5 min edge cache; `BPBD_URL`); siaga is BPBD's own status per reading (cell class `siaga1`–`siaga4`, matching the page legend); post coordinates from OSM in `config/gauges.yaml` | No terms published; **use approved with credit to BPBD DKI Jakarta / Dinas SDA** | **Primary** upstream gauge evidence | ✅ |
| **PetaBencana.id flood gauges** | Gauge levels | — | `/floodgauges` returns **0 features** | CC BY-NC 4.0 | Fallback only, if the feed returns | ⚠ |
| **PetaBencana.id flooded areas** | RT polygons with BPBD-entered flood state (1–4) | Live feed inactive (last update 2024-09-27); archive: **518 areas for 1–4 Jan 2020**, none for 2025/2026 | `/floods`, `/floods/archive` | CC BY-NC 4.0, attribution | Not used: the archive has no geometry and the area table is not public (M2) | ⚠ |
| **FABDEM v1.2** | Bare-earth DEM (buildings and trees removed) | 30 m; static | `data.bris.ac.uk/…/S10E100-N00E110_FABDEM_V1-2.zip` (679 MB; keep the AOI tiles) | CC BY-NC-SA 4.0 | HAND, low-lying susceptibility | ✅ |
| **JRC Global Surface Water v1.4** | Water occurrence 1984–2021 | 30 m; static | `storage.googleapis.com/global-surface-water/downloads2021/occurrence/occurrence_100E_0Nv1_4_2021.tif` (52 MB) | CC BY 4.0 | Permanent-water mask | ✅ |
| **ESA WorldCover 2021 v200** | Land cover (built-up, cropland, …) | 10 m; static | S3 tiles `…_S06E105_Map.tif`, `…_S09E105_Map.tif` (36 MB each) | CC BY 4.0 | Built-up → "not assessed"; cropland flag | ✅ |
| **WorldPop 2025** (constrained) | Population | 100 m; yearly | `data.worldpop.org/…/idn_pop_2025_CN_100m_R2025A_v1.tif` (169 MB, clip to the AOI) | CC BY 4.0 | Exposure (people in flagged kelurahan) | ✅ |
| **WorldPop Global2 age–sex** (R2025A, 2025) | People per 100 m cell by sex and 5-year age group | 100 m; yearly | `data.worldpop.org/GIS/AgeSex_structures/Global_2015_2030/R2025A/2025/IDN/v1/100m/` (per band; clip to the AOI, keep only bands used) | CC BY 4.0 | Vulnerability: density, sex ratio, age ratio (§9.6) | ✅ M1.5 |
| **Overture Maps buildings + places** | Building footprints; facilities (schools, health, police, fire, power) | Monthly releases | S3 GeoParquet, AOI bbox filter in DuckDB | ODbL / CDLA-Permissive 2.0 | Vulnerability: houses, facilities, poverty proxy (§9.6) | ✅ M1.5 |
| **BPS poverty and PDRB** (kab/kota) | Poverty rate, GRDP, disability prevalence | Yearly | BPS publications / tables (13 kab/kota, entered in a reviewed CSV) | BPS open data, attribution | Vulnerability (§9.6) | ✅ M1.5 |
| **Admin boundaries (adm4)** | 1,505 desa/kelurahan polygons in scope | Static (HDX update 2026-12-18) | HDX COD-AB `idn_admin_boundaries.gdb.zip`, layer `idn_admin4`. **BPS codes**, crosswalked by name to Kemendagri codes (95.1 % unique match; 5/5 matched codes return BMKG data) | CC BY-IGO | Spatial unit | ✅ |
| **Kemendagri code list** | Official adm4 codes and names (Kepmendagri 300.2.2-2138/2025) | Static | `cahyadsn/wilayah` `db/wilayah.sql` | MIT | Join key to BMKG and PetaBencana | ✅ |
| **Protomaps basemap** | OSM vector basemap (dark, desaturated) | Daily planet builds (latest `20261218.pmtiles`) | `pmtiles extract` to the AOI (size measured in M1) | ODbL | "Map" basemap | ✅ |
| **EOX Sentinel-2 cloudless** | Cloud-free mosaic | Yearly (latest layer `s2cloudless-2025_3857`) | WMTS `tiles.maps.eox.at/wmts/1.0.0` | CC BY-NC-SA 4.0 | "Satellite" basemap | ✅ |
| **Sen1Floods11** v1.1 (hand-labelled) | 446 Sentinel-1 VV/VH chips (512 px, 10 m) with hand-drawn water labels from 11 flood events; fixed train / valid / test split | Static | Public GCS bucket `sen1floods11` over HTTPS (`storage.googleapis.com/sen1floods11/v1.1/...`); only `S1Hand`, `LabelHand` and the split CSVs (~1 GB) | CC BY 4.0 | U-Net training and SAR Stage 1 test (§9.1, §9.4) | — M2 |
| **Validation truth** | PetaBencana `reports/archive` + `floods/archive`, BPBD RT/RW lists, BNPB DIBI, GFM archive | Event-level | API / PDF / news | Mixed | Validation only | ⚠ 2025/2026 events rely on reports and news lists |

**Tiling:** pyogrio's bundled GDAL 3.12 writes PMTiles directly, so no Docker or tippecanoe is needed for vector tiles.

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
   Cloudflare Worker cron (17 * * * *) → GitHub Actions workflow_dispatch
                        — hourly: rain, gauges, reports, BMKG, GFM → transform → publish
                        — 6-hourly: new S1 pass? → detect → publish
   Airflow 3 (Docker, LocalExecutor, laptop) — full DAGs, backfills, method re-runs,
                                               validation, static layers
```

| Layer | Choice | Why |
|---|---|---|
| Ingestion | Python package `floodlens` (httpx, pystac-client, rioxarray) exposed as a CLI | One codebase called by both schedulers |
| Rainfall adapter | `floodlens.ingest.rain`: every provider returns the same frame (`obs_start`, `obs_end` UTC, `cell_lon`, `cell_lat`, `rain_mm` NULL when missing, `provider`) into one bronze table `rain`; `rainfall.provider` in `config/sources.yaml` picks the provider (now `imerg_early`) | A provider can vanish without notice (GSMaP, 2026-11); swapping it changes no dbt model and no web code |
| Storage | Files: Parquet/GeoParquet + COG on laptop disk and R2 | No server to keep alive. Cheap, portable, inspectable |
| Warehouse | DuckDB + spatial extension | Runs inside any job (CI, Actions, Airflow). PostGIS would need an always-on host, which breaks the laptop-off constraint |
| Transformations | dbt-duckdb (staging → intermediate → marts), external Parquet to R2 | Recognisable, tested SQL; lineage docs |
| Orchestration | Airflow 3 in Docker (LocalExecutor, Postgres metadata) for full, backfill and heavy runs; GitHub Actions for always-on incremental runs, triggered hourly by a Cloudflare Worker cron | Airflow shows orchestration depth. Actions keeps it live for free |
| Data quality | pandera at ingest (trust boundary); dbt tests; dbt source freshness → "data age" | Failed checks quarantine a partition instead of publishing it |
| Serving | Static JSON + PMTiles on R2, served on the site's own origin by a Pages Function (`web/functions/{data,static}`, R2 binding, Range support) | Free; no CORS; `*.r2.dev` is blocked by Indonesian ISP filters (§13) |
| Frontend hosting | Cloudflare Pages | Free, same provider as R2, simple CORS |
| Containers | docker-compose: Airflow + a worker image with the CLI (the same image CI uses) | Reproducible |

**Serving detail.** Kelurahan boundaries ship as one static PMTiles file. The hourly status is a small JSON keyed by kelurahan code and joined on the client with MapLibre `feature-state`, so tiles are never rebuilt hourly. Charts read small JSON files: `timeline.json` (the last 168 hours: status per kelurahan, rain per IMERG cell, gauge readings, reports and satellite passes), `places.json` (name, kecamatan, kab/kota, centroid and HAND per kelurahan), and one static file per historical event in `web/public/events/`. A public **replay seed** for event 2025-03 (`data/seed/2025-03.tar.gz`: the event lake's bronze and static tables, 4.8 MB, sha256 pinned in `config/seeds.yaml`) lets anyone replay that event with `python -m floodlens seed` and `backfill --replay-only`, without source accounts. A **data-quality badge** endpoint, `/badge/data` (Pages Function), turns `now.json` into shields.io JSON at request time: red when the last run is over 3 h old ("stalled") or `now.json` is unreadable, yellow when a source other than the satellite is stale, green otherwise.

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
6. **Machine learning is allowed** (user decision, 2026-12-19), and the best algorithm is chosen on evidence. M2 compares, on the §9.4 validation events:
   - (a) the log-ratio + Otsu baseline above;
   - (b) a **U-Net (ResNet-34 encoder) trained on Sen1Floods11** Sentinel-1 VV/VH chips (open, CC BY 4.0). VV/VH only: Sen1Floods11 has no pre-event image, so the reference cannot be a training input; the step-3 masks are applied after prediction, as for (a). It fits the RTX 3060 6 GB at 512 px tiles.
   - (c) GFM.

   **Selection is two-stage** (§9.4). Stage 1 scores (a) and (b) per pixel on the Sen1Floods11 hand-labelled test split. Stage 2 scores (a), (b) and (c) per kelurahan on the local events, in open (not built-up) kelurahan only. The best Stage 2 F1 wins; Stage 1 breaks a tie. Agreement with GFM is reported but never used to pick, because GFM is itself a candidate. The choice is recorded in the decision log. Urban areas stay "low detectability" whichever wins: no S1 intensity model reliably sees street-level water.

### 9.2 Evidence per kelurahan-hour
| Evidence | Source | Window |
|---|---|---|
| Rain accumulation | NASA IMERG Early (via the rainfall adapter) | 3 h, 24 h |
| Active weather warning | BMKG CAP | current |
| Upstream gauge siaga level | BPBD DKI water level (siaga as published by BPBD per reading); PetaBencana gauges only if that feed returns | latest reading |
| Crowd flood reports | PetaBencana | last 6 h |
| (context, not evidence) | BMKG kelurahan forecast: weather category only, no rain amount | next 24 h |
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
- **Events and their Sentinel-1 passes** (searched 2026-12-19; Planetary Computer RTC, cross-checked on CDSE). Every pass is S1A; the pre-event reference is the dry-season (Jul–Sep) median of the same track in the year before.

  | Event | Status window (WIB) | SAR pass (WIB) | Track | AOI cover |
  |---|---|---|---|---|
  | 1 Jan 2020 (Jabodetabek) | 31 Dec 2019 – 3 Jan 2020 | 2 Jan 2020 18:15 | asc 98 | full |
  | 20 Feb 2021 | 19 – 22 Feb 2021 | 22 Feb 2021 05:33 | desc 47 | full |
  | 4 Mar 2025 (Bekasi) | 3 – 5 Mar 2025 | 4 Mar 2025 05:25 | desc 149 | east of 107.07°E only (not Bekasi city): SAR scored on that strip |
  | Jan 2026 (Jakarta) | 17 – 19, 22 – 25, 28 – 31 Jan 2026 | 18 Jan and 30 Jan 2026 18:15 (no pass near the 23 Jan peak) | asc 98 | full |
- **Metrics:**
  - kelurahan-level hit rate, precision and false-alarm rate against BPBD RT/RW lists and PetaBencana reports. **Truth per event:** PetaBencana `reports/archive` plus reviewed BPBD/news kelurahan lists (`docs/validation/truth/`). The 2020 `floods/archive` areas cannot be used: the archive gives only `area_id` and state, and the area polygons are not published (checked in M2).
  - **SAR Stage 1:** pixel CSI and F1 of Otsu (single image) and the U-Net on the Sen1Floods11 hand-labelled test split.
  - **SAR Stage 2:** per-kelurahan precision, recall, F1 and CSI of Otsu, U-Net and GFM against the event truth, in open kelurahan observed by the pass; pixel CSI between each own mask and GFM is reported as agreement only.
  - lead time of "Waspada hujan" before the first report.
- **Output:** `docs/validation/` (report plus metrics table) and the dashboard's Method tab.

### 9.5 Revising the method
- A new method is a new YAML version (`v2.yaml`). Gold marts carry a `method_version` column.
- Airflow's `backfill_method` DAG re-runs chosen events or date ranges. Results sit side by side, so the Compare tab shows v1 against v2 and the validation report shows both.

### 9.6 Flood vulnerability (Perka BNPB 2/2012) — M1.5
**Why:** "Is my area flooding?" needs a second question: "who gets hurt if it does?". BPBDs, including BPBD DKI (*Kajian Risiko Bencana DKI 2022–2026*), assess this with **Perka BNPB No. 2/2012**, *Pedoman Umum Pengkajian Risiko Bencana* (Risk = Hazard × Vulnerability / Capacity). BNPB is drafting a replacement (Ranperban); we follow the regulation in force.

**Index** (weights from Perka 2/2012 as applied to floods; every weight and class threshold is re-checked against the regulation text, with page numbers, in `config/method/vulnerability_v1.yaml`):
- **Flood vulnerability = 0.40 social + 0.25 economic + 0.25 physical + 0.10 environmental.**
- Social: population density 60 %; sex ratio, poverty ratio, disability ratio and age-group ratio (< 5 and ≥ 65 years) 10 % each.
- Physical: houses 40 %, public facilities 30 %, critical facilities 30 %.
- Economic: productive land 60 %, GRDP (PDRB) 40 %.
- Environmental: protected/natural forest, mangrove, shrub and swamp area.

**Deviations at kelurahan level** (each is shown in the Method tab and in `docs/method.md`):
| Problem | What we do |
|---|---|
| Perka's absolute classes saturate in Jabodetabek (density > 1,000 people/km² almost everywhere → all "high") | Compute the faithful Perka score and class **and** a relative class: each raw indicator ranked across the AOI (percentile), combined with the same Perka weights, split into tertiles. The map shows the relative class; the popover also shows the Perka class |
| Poverty is not open below kab/kota | BPS kab/kota poverty rate, scaled within each kab/kota by a building-footprint proxy: the share of buildings with footprint below a threshold set in the YAML (small, dense housing). Labelled "proksi" |
| Disability is not published per kelurahan, nor per kab/kota | BPS Long Form SP2020 (2022) province prevalence (type 3, age 5+), constant inside a province |
| Perka prices assets in rupiah but gives no unit prices; Jabodetabek publishes none we can cite | Conservative floors with sources in the YAML: BNPB's severely-damaged-house grant per building and per facility; one rice season per ha for productive land. They affect only the Perka class |
| Capacity is a questionnaire per region | Not computed. We publish **vulnerability, never "risk"** |
| GRDP is per kab/kota | Allocated to kelurahan by built-up area share |

**Data:** WorldPop Global2 R2025A age–sex 100 m (2025), Overture Maps buildings and places (AOI bbox, read by DuckDB from S3 GeoParquet), BPS poverty and PDRB per kab/kota, ESA WorldCover 2021, unit building values in the YAML with their source.

**Output:** gold mart `mart_kelurahan_vulnerability` (one row per kelurahan, with `method_version`), published as `vulnerability.json`; a "Kerentanan" map layer (a sequential single-hue ramp, not the hazard ramp) and a per-kelurahan breakdown popover. Its sanity check compares the poverty proxy with the DKI RW-kumuh (slum RW) list.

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

**Compare** shows two moments, A and B. Each is an hour from the 7-day window or from a past event. The map splits with a swipe slider, and the KPIs show the change B − A. It answers "is it getting worse?".

### 10.3 Layout (desktop ≥ 1280 px)
```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ Cloudbreak Atlas [Sekarang][Riwayat][Bandingkan][Metode] KPI KPI KPI KPI KPI ID|EN│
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
  - a multi-series chart for the AOI (hourly rain bars plus gauge level lines coloured by BPBD's siaga per reading);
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
  - attributions (PetaBencana, BMKG, Copernicus, NASA GPM IMERG, OSM, EOX).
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
  - `npm --prefix web run dev`.
- **Secrets:** `.env` (git-ignored) locally; GitHub secrets in CI. They cover R2 keys, the Earthdata Login token (`EARTHDATA_TOKEN`) and GFM.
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
| M0 ✅ (2026-12-19) | Feasibility spike | Live-test every source in §7; measure the actual 2026 Sentinel-1 revisit over the AOI; confirm licences (BPBD feed, boundaries); check that adm4 codes match BMKG | A notebook is committed, and §7 is updated with verified endpoints, latency and licences. **Met:** `notebooks/m0_feasibility.ipynb`; §7 verified, with GSMaP, GFM and R2 blocked pending accounts (deferred to M1 by the user) |
| M1 | MVP | **First:** create Earthdata Login, GFM and R2 accounts and verify them (M0 deferral); BPS→Kemendagri crosswalk to ≥ 99 % (fuzzy match + reviewed override CSV); measure the basemap extract. Then: repo scaffold + CI; hourly GitHub Actions job (rain, gauges, reports, BMKG, GFM → bronze/silver/gold → R2); bilingual "Sekarang" dashboard on Cloudflare Pages with status map, data-age chips, disclaimer; README | The public URL updates hourly for 7 consecutive days with the laptop off, and CI is green |
| M1.5 ✅ (2026-12-19) | Flood vulnerability (§9.6) | Perka 2/2012 weights and thresholds verified with page references; WorldPop age–sex, Overture buildings/places, BPS tables, WorldCover → `mart_kelurahan_vulnerability`; `vulnerability.json`; "Kerentanan" layer and breakdown popover. Built while the M1 soak runs | The layer and the breakdown are live on the public URL; every weight and threshold in `config/method/vulnerability_v1.yaml` has a source and page reference; the RW-kumuh sanity check is published in `docs/validation/` |
| M2 ✅ (2026-12-19) | Own SAR method + validation | Airflow docker-compose stack; SAR masks (HAND, permanent water, built-up, cropland); v1 SAR mask chosen from Otsu baseline vs. U-Net (Sen1Floods11) vs. GFM by the two-stage validation (§9.1 step 6, §9.4); backfill of the 4 validation events; validation report | The metrics table is in `docs/validation/`, and the Method tab is live |
| M3 ✅ (2026-12-20) | Full dashboard | AOI draw, right-rail charts, scrubber, linked highlighting, History and Compare tabs, tablet and mobile layouts | Playwright passes at 375 / 820 / 1440 px, and the impeccable critique fixes are applied |
| M4 | Launch polish | Architecture diagram, ADRs, data-quality badge, LinkedIn-ready README with GIF | An outside reader runs `docker compose up` and reproduces one event backfill from the README alone |
| Stretch | — | Urban InSAR-coherence detection; change-aware U-Net (new water, not seasonal ponds); 3D pitch/hillshade toggle; Telegram alert bot | Only started after M4 |

## 13. Risks and trade-offs
| Risk | Mitigation |
|---|---|
| GitHub's `schedule` (and `push`) events never fired in this repo (2026-12-19/20); its cron also starts 5–30 min late and stops after 60 idle days | A Cloudflare Worker cron dispatches `hourly.yml` (ADR 0007); if the token expires the Worker run fails and the README's data badge turns red after 3 h |
| The BPBD page changes layout, or BPBD objects to its use (no published terms; use approved by the user with credit) | Parser test with a saved fixture; credit BPBD DKI Jakarta / Dinas SDA; stop on request; shown as "stale", never hidden |
| Planetary Computer access or latency changes | CDSE openEO fallback; GFM always covers the satellite layer |
| A single rain provider goes dark (JAXA GSMaP was suspended on 2026-11-18 with no restart date) | Rain sits behind one adapter (§8) with a provider switch in config; IMERG Early is primary; rain is NULL (never 0) and the source shows "stale" when the provider fails, which drops confidence to Low |
| IMERG Early arrives ~4.6 h after the half-hour (vs. hourly gauges and reports) | The rain chip shows the observation time, not the fetch time; rain is "watch" evidence, gauges and reports carry the "now" |
| Earthdata Login tokens expire after 60 days | Token in GitHub secrets; an auth failure marks rain stale and fails loudly in the run record; renew it on a calendar reminder |
| Satellite revisit is only every 8 days at the median, from a single satellite (S1D) | Satellite stays confirmation, not the live signal; a S1D outage means no new images, shown explicitly |
| HDX boundaries use BPS codes and the crosswalk by name is imperfect (95.1 % in M0) | Fuzzy match + reviewed override CSV in M1; unmatched kelurahan are still shown but get no BMKG forecast |
| Non-commercial licences (PetaBencana, FABDEM, EOX) | Fine for a non-commercial portfolio; licence table in the README |
| The site is mistaken for an official warning | Own status vocabulary; persistent disclaimer; links to BPBD and BMKG |
| Laptop RAM and disk limits | Windowed processing; 8 GB Docker cap; retention task; disk-budget check in the `static_layers` DAG |
| R2 free tier (10 GB storage, 10M reads/month) | Small JSON; PMTiles range reads; no full rasters published; monitor usage |
| Indonesian ISP filters block `*.r2.dev` (verified 2026-12-19: Telkomsel "Internet Baik" answers with its own certificate) | Do not serve public data from `r2.dev`; a Pages Function serves it on the site's origin (§8) |
| BPBD DKI resets connections from GitHub runner IPs (verified 2026-12-19, 2/2 runs) | Hourly job reads BPBD through a Cloudflare Pages Function relay (verified: 12/12 readings parse); if Cloudflare is blocked too, gauges show stale |
| Scope creep | Ponytail rules; stretch items only after M4 |

**Trade-offs accepted**
- Airflow does not run 24/7 in public. GitHub Actions does the always-on part and calls the same CLI. The README states this honestly.
- Rule-based status for the evidence combination (explainable, easy to validate). ML is allowed for the SAR flood mask, where the best algorithm wins on validation (§9.1).
- The kelurahan is the spatial unit: readable for the public, but coarse for small local floods.

## 14. Open questions
- ~~Custom domain~~ Closed: keep `cloudbreak-atlas.pages.dev` (decided 2026-12-20).
- Whether JAXA restores GSMaP; if so, add it as a second provider behind the rainfall adapter.

## 15. Decision log
| Date | Decision | Reason |
|---|---|---|
| 2026-12-19 | Multi-source monitor; satellite confirms and archives | S1 revisit (measured in M0: 8 d median, 12 d max) is longer than typical flood duration (1–3 d); urban double bounce |
| 2026-12-19 | GitHub Actions for always-on runs; Airflow on the laptop for full, backfill and heavy runs | IDR 0 cost; laptop not always on |
| 2026-12-19 | Bilingual, Bahasa Indonesia default | Residents are the main public audience; recruiters need English |
| 2026-12-19 | APEX dropped; Ponytail + ruff/mypy/ESLint/Prettier/sqlfluff | APEX could not be identified |
| 2026-12-19 | DuckDB + dbt lakehouse instead of PostGIS | No always-on server available |
| 2026-12-19 | 2D-only centre map; tabs Now / History / Compare / Method | Flat terrain; public clarity; research credibility |
| 2026-12-19 | M0: BPBD DKI water level is the primary gauge source, used with credit to BPBD DKI Jakarta / Dinas SDA | PetaBencana gauge feed is empty; BPBD publishes no terms; user approved use with credit |
| 2026-12-19 | M0: §6 revisit corrected from 2–6 d (assumed) to 8 d median / 12 d max (measured) | Only Sentinel-1D covers the AOI after June 2026 |
| 2026-12-19 | M0: PetaBencana flooded areas (`floods`, `floods/archive`) added as a source | 2020 archive gives 518 BPBD-entered flooded areas for validation; live feed inactive since 2024 |
| 2026-12-19 | M0: BMKG kelurahan forecast is context only | It has no rainfall amount, only a weather category |
| 2026-12-19 | M0: HDX COD-AB (BPS codes) + name crosswalk to Kemendagri codes (cahyadsn/wilayah, MIT) | HDX has the best open adm4 polygons, but BMKG and PetaBencana use Kemendagri codes; M0 match 95.1 %, 0 duplicates |
| 2026-12-19 | M0: GSMaP, GFM and R2 verification deferred to the start of M1 | Accounts not created yet (user decision) |
| 2026-12-19 | Machine learning allowed for the SAR flood mask; the best of Otsu baseline / U-Net (Sen1Floods11) / GFM is chosen by validation in M2 | User decision; choose on evidence, not by assumption |
| 2026-12-19 | GSMaP dropped; NASA IMERG Early is the primary rain source | JAXA suspended the GSMaP sites and FTP on 2026-11-18 (unauthorized access, no restart date); JAXA Earth API GSMaP is not near real time and stopped on 2026-11-15; IMERG Early measured live at 4.6 h median latency |
| 2026-12-19 | Rainfall behind a single adapter (`floodlens.ingest.rain`) with one bronze schema and a provider switch in config | One provider already failed without notice; switching must not touch dbt or the web app |
| 2026-12-19 | M1: gauge siaga taken from the BPBD page itself, not from a threshold table | M0 read only the cell text; each reading's cell carries class `siaga1`–`siaga4`, explained by the page legend. Using the source's own status follows §9 ("as reported by the source") and needs no threshold guesses |
| 2026-12-19 | Vector tiles via pyogrio's bundled GDAL (PMTiles driver) instead of tippecanoe/Docker | Verified in M0; no extra tool needed |
| 2026-12-19 | Product renamed from the working name "Banjir Lens Jabodetabek" to **Cloudbreak Atlas** in user-facing text, README, PRD and CLAUDE.md; the Python package `floodlens` and the bucket names stay unchanged | User decision; internal names are not user-facing, so renaming them would only churn code and storage paths |
| 2026-12-19 | M1: GFM is read per Sentinel-1 scene (`scene-product`), every Equi7 tile in the zip, summed per kelurahan; an incremental ingest with nothing new writes no partition | Verified live: the per-product download covers one tile only (10 kelurahan instead of 1,505); an empty write would overwrite a same-hour retry's data |
| 2026-12-19 | M1: IMERG Early read as an OPeNDAP AOI subset (DAP4 CSV), not whole HDF5 granules | ~1 KB and ~2 s per half-hour, no `h5py` dependency; verified live |
| 2026-12-19 | M1: every rain run looks back 32 h (24 h window + 8 h max age) and fetches only half-hours not yet in bronze; incremental ingests append to the hour's partition | IMERG Early publishes half-hours out of order (5 of the newest 10 were missing on 2026-12-19 01:10Z); resuming from the newest one would lose late arrivals |
| 2026-12-19 | New milestone M1.5: flood vulnerability per kelurahan (Perka BNPB 2/2012), built during the M1 soak | User request; static yearly data, independent of the hourly pipeline |
| 2026-12-19 | Poverty proxy = BPS kab/kota rate × building-footprint small-house share | User decision; kelurahan poverty is not open data |
| 2026-12-19 | Map shows a relative vulnerability class (AOI tertiles); the Perka class is in the popover; "risk" is never shown | Perka's absolute classes saturate in Jabodetabek; capacity is not computed |
| 2026-12-19 | M1: DuckDB and dbt write the lake with the `r2://` scheme (DuckDB `TYPE r2` secret; dbt target `r2`) | Verified live: a full hourly run on `r2://floodlens-lake` passes; no `s3://` endpoint setup needed |
| 2026-12-19 | M1: npm instead of pnpm for the web app | npm ships with Node; pnpm adds a tool for no gain at this size |
| 2026-12-19 | M1: the hourly workflow keeps itself alive by re-enabling itself through the GitHub API, instead of a third-party keepalive action | One `gh api` line; no third-party code with `actions: write` access |
| 2026-12-19 | M1: public data and tiles served through a Pages Function proxy on the site's own origin (R2 binding), not `*.r2.dev`; repo `cloudbreak-atlas` | User decision. Telkomsel's "Internet Baik" filter blocks `*.r2.dev`; the proxy is free and removes CORS. Limit: 100K function requests/day on the free tier. An R2 custom domain can replace it at M4 |
| 2026-12-19 | M1: CI reads BPBD water levels through a Cloudflare Pages Function relay (`/bpbd/waterlevel`, fixed upstream URL, 5 min edge cache) | User decision. bpbd.jakarta.go.id resets TCP from GitHub runners; the relay is free, adds no load beyond one fetch per 5 min, and laptop-off stays true |
| 2026-12-19 | M1.5: Perka 2/2012 values verified against the regulation text (Lampiran pp. 16-44); social = density 60 % + four vulnerable-group ratios at 10 %; environmental flood weights 30/30/10/10/20 (protected forest, natural forest, mangrove, shrub, swamp) | Read from the regulation itself; matches §9.6. The index has no separate class boundaries in Perka, so the thirds Perka uses for every other index apply |
| 2026-12-19 | M1.5: relative class from AOI percentile ranks of the raw indicators (Perka weights), not from tertiles of the Perka score | Perka scores are steps of 1/3, so many kelurahan tie; tertiles of tied scores would split identical kelurahan by code order |
| 2026-12-19 | M1.5: disability at province level; unit values in rupiah are cited floors | BPS publishes LF SP2020 disability by province only; no citable Jabodetabek unit prices. Unit values cancel out of the relative (rank) class |
| 2026-12-19 | M2: SAR mask chosen in two stages: Sen1Floods11 pixel test (Otsu vs U-Net), then per-kelurahan F1 on the local events in open kelurahan (Otsu, U-Net, GFM); GFM agreement reported, not used to pick | User decision. Scoring against GFM is circular because GFM is a candidate |
| 2026-12-19 | M2: validation passes fixed per event (§9.4 table); Jan 2026 uses the 18 Jan and 30 Jan passes; 4 Mar 2025 SAR scored only on the track-149 strip east of 107.07°E | User decision. Measured passes: none near the 23 Jan 2026 peak; the only 2025 pass during the flood misses Bekasi city |
| 2026-12-19 | M2: U-Net input is VV/VH only; masks applied after prediction | User decision. Sen1Floods11 has no pre-event image to train a reference input |
| 2026-12-19 | M2: validation truth = PetaBencana report archive + reviewed BPBD/news kelurahan lists for every event; `floods/archive` dropped | The archive returns only `area_id`/state; area polygons are served only for currently flooded areas, so the 518 areas of 2020 cannot be mapped |
| 2026-12-19 | M2: v1 `sar_mask` = **gfm**. Stage 2 F1 (unet 0.052, gfm 0.051, otsu 0.047) is a tie under the 0.01 rule, so GFM stays; the live satellite layer is unchanged | Open-area truth is thin (11 kelurahan over three events; the 2025 pass covers 6 % of the AOI). The U-Net, trained as a water segmenter, marks seasonal fishponds and misses flooded paddies (pixel CSI vs GFM 0.03; Otsu 0.49–0.63); a change-aware U-Net is an M3 candidate |
| 2026-12-19 | M2: the live pipeline runs method v1. GFM evidence is dropped for kelurahan with built-up share ≥ `open_built_share_max` (0.5), as in Stage 2 | Radar cannot see water between buildings, so GFM's "dry" there is no evidence; counting it showed dense kelurahan as observed and safe. v1 differs from v0 only in the SAR keys |
| 2026-12-19 | M3: the Compare tab compares two moments (hours from the 7-day window or a past event) with a swipe map and KPI deltas B − A | User decision. It answers "is it getting worse?" directly |
| 2026-12-19 | M3: the change-aware U-Net moves from "M3 candidate" to Stretch, after M4 | User decision. M3 stays a dashboard milestone |
| 2026-12-19 | M3: event timelines are static files in `web/public/events/`, written by `publish-events` from the replay lakes | Past events never change; no R2 upload or credentials are needed, and each file stays under 5 MB |
| 2026-12-19 | M3: satellite extent polygons and BMKG warnings show only at the latest hour; past hours show status, rain, gauges, reports and pass ticks | Polygons per pass would make the event files large, and warnings have no archive. The status already includes the satellite flag |
| 2026-12-19 | M3: gauge KPIs and chart lines are not filtered by the AOI | Floodgates and upstream posts (Katulampa, Depok) warn about areas downstream of them, not around them |
| 2026-12-20 | M3: UI typeface is Inter (self-hosted via `@fontsource-variable/inter`), replacing Plus Jakarta Sans | Owner request; Inter has tabular figures and holds up at the small sizes of KPI labels and the scrubber |
| 2026-12-20 | M4: a public replay seed for event 2025-03 (bronze + static, 4.8 MB) in the public bucket; reproducing an event needs no accounts. The full ingest path stays documented | User decision. Licences allow it with attribution: HDX COD-AB CC BY-IGO, WorldPop CC BY 4.0, PetaBencana CC BY-NC 4.0 (location, time, depth and link only), Copernicus GFM and NASA IMERG open; BPS tables public |
| 2026-12-20 | M4: the hourly trigger moves to a Cloudflare Worker Cron Trigger (`web/worker`, 17 * * * *) calling GitHub's `workflow_dispatch`; `hourly.yml` loses its `schedule` and keepalive | User decision. GitHub `schedule` and `push` events never fired in this repo (all 20 runs to 2026-12-20 were dispatches), while dispatch works; Cron Triggers are free |
| 2026-12-20 | M4: the data-quality badge is computed at request time from `now.json` (`/badge/data`), not written by the hourly job; a stale satellite source does not turn it yellow | A file written by the hourly job would keep saying "fresh" after the job stalls. Sentinel-1 gaps of 6–12 days between passes are normal |
| 2026-12-20 | M4: no custom domain; the site stays at `cloudbreak-atlas.pages.dev` | User decision. Free, and the README, badge and link preview already point there |
