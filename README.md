# Cloudbreak Atlas

A near real-time flood monitor for Jabodetabek (Jakarta, Bogor, Depok, Tangerang, Bekasi). Every hour it combines satellite rainfall, river and floodgate water levels, crowd flood reports, BMKG nowcast warnings and Sentinel-1 flood maps. For each of the 1,505 kelurahan/desa it shows where flooding is indicated now, how confident that indication is, and how old each data source is. The dashboard is in Bahasa Indonesia by default, with English available.

It is a spatial-data-engineering portfolio project: a tested, reproducible pipeline that keeps the site updating while the developer's laptop is off.

> **Not an official warning.** For official information, follow BPBD DKI Jakarta and BMKG.

Live site: https://cloudbreak-atlas.pages.dev

## How to read the map

- **Colour** shows our derived status per kelurahan: no indication, rain watch, flood indicated or flood confirmed. These are our own labels, not BPBD's *siaga* levels.
- **Confidence** (low / medium / high) shows how many independent sources agree and how fresh they are.
- **Data-age chips** show when each source last delivered data. A stale source is marked as stale, never hidden.
- **Satellite layer:** when no recent Sentinel-1 image exists, the map says so. A grey map means "no image", not "safe".

## Dashboard

- **Sekarang (Now):** the last 7 days, hour by hour. Drag the timeline under the map (or use the arrow keys) to replay any hour; an hour without a pipeline run shows "no data", never "safe". Draw a box or pick a kab/kota or kecamatan, and the numbers, the affected-area chart and the rain and water-level chart cover that area only. Click an alert or a kelurahan for its details.
- **Riwayat (History):** the four validation floods, replayed the same way, with how well the status did on each.
- **Bandingkan (Compare):** two moments side by side on a swipe map, with the change in each number.
- **Metode (Method):** the validation tables and the method's limits.

On a tablet, the alerts open from the bell and the area panel folds away. On a phone, the page scrolls: a one-line summary, the map, the timeline, then tabs for alerts, area and timeline. The Playwright tests save screenshots of every tab at 375, 820 and 1440 px to `web/test-results/`.

## Architecture

```
 Sources ──► INGEST (Python CLI, pandera checks) ──► BRONZE Parquet (hourly partitions, R2)
                                                          │  dbt-duckdb + DuckDB spatial
                                                          ▼
                                              SILVER ──► GOLD marts (+ method_version)
                                                          ▼
                                 PUBLISH: small JSON + PMTiles ──► Cloudflare R2
                                                          ▼
                         Cloudflare Pages (Vite + MapLibre; a Pages Function serves /data, /static)
```

- **One CLI:** `python -m floodlens <task>`, called by every scheduler. No logic lives in workflow files.
- **Always-on:** a GitHub Actions cron runs `hourly` every hour (ingest → dbt → publish to R2).
- **Airflow (M2):** Airflow 3 in Docker runs the full, backfill and heavy jobs (the SAR method) on the developer's laptop. It is not running 24/7 in public; GitHub Actions does the always-on part.

The full design is in [PRD.md §8](PRD.md#8-architecture).

## Method

The status rules combine BPBD gauge *siaga*, PetaBencana reports, BMKG warnings, IMERG rainfall over 3 h and 24 h, and the Copernicus GFM flood fraction per kelurahan. Thresholds live in [`config/method/`](config/method), each with its reason. See [PRD.md §9](PRD.md#9-analysis-method-v1).

**Validation (M2).** Four past floods (Jan 2020, Feb 2021, Mar 2025, Jan 2026) were replayed hour by hour. On the same events we compared three Sentinel-1 flood masks: Otsu change detection, a U-Net trained on Sen1Floods11, and Copernicus GFM. The three tied on the open land radar can see, so method v1 keeps GFM. The live hourly job runs v1, which also ignores GFM in mostly built-up kelurahan, where radar cannot see water. The status catches most kelurahan that had crowd reports, but none of the ones known only from news. The report, with all tables and limitations, is [docs/validation/report.md](docs/validation/report.md); the site's **Metode** tab shows the same numbers.

The **Kerentanan** (flood vulnerability) layer ranks kelurahan with the Perka BNPB 2/2012 index; it shows vulnerability, not risk. Method and deviations: [docs/method.md](docs/method.md); sanity check against the official slum-RW list: [docs/validation/vulnerability_sanity.md](docs/validation/vulnerability_sanity.md).

## Sources and licences

| Source | Used for | Licence / terms |
|---|---|---|
| NASA GPM IMERG Early (GES DISC) | Rainfall | NASA open data |
| BPBD DKI Jakarta water levels | River and floodgate gauges | Used with credit to BPBD DKI Jakarta / Dinas SDA |
| PetaBencana.id | Crowd flood reports | CC BY-NC 4.0 |
| BMKG nowcast (CAP) | Heavy-rain warnings | Free, credit BMKG |
| Copernicus GFM | Sentinel-1 flood extent | Copernicus free and open |
| HDX COD-AB, Kemendagri code list | Kelurahan boundaries and codes | CC BY-IGO; MIT |
| Protomaps (OpenStreetMap) | Basemap | ODbL |

The full table with access details is in [PRD.md §7](PRD.md#7-data-sources).

## Local development

```bash
uv sync                               # Python 3.12
cp .env.example .env                  # add your own credentials
uv run python -m floodlens hourly     # writes data/lake and dist/public
npm --prefix web ci
npm --prefix web run dev
```

## Airflow (local orchestration)

GitHub Actions runs the public hourly job. On this machine, Airflow 3 runs the heavy, on-demand
work: static layers, event backfills and validation. Every task is one
`python -m floodlens <task>` call, so a DAG never holds logic of its own.

```bash
docker compose up -d                  # http://localhost:8080, login airflow / airflow
docker compose exec airflow-scheduler airflow dags list-import-errors
docker compose down
```

| DAG | Tasks |
|---|---|
| `static_layers` | build-static → build-vulnerability → build-sar-masks |
| `backfill_method` | sar-event → build-truth → backfill, for one `event_id` |
| `validate` | validate-stage2 → validate |
| `hourly` | hourly, against the local lake only; created paused |

The stack uses LocalExecutor and Postgres 16, capped at 6.5 GB of memory in total. Tasks run in
the scheduler container, with torch on CPU there.

## Tests

```bash
uv run ruff check . && uv run mypy src && uv run sqlfluff lint dbt/models && uv run pytest
uv run pytest -m live tests/live      # calls the real sources
npm --prefix web run lint && npm --prefix web test && npm --prefix web run e2e
```

CI runs all of these on every push ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

## Roadmap

- **M1:** hourly "Sekarang" (Now) dashboard, live on the public URL.
- **M1.5:** flood vulnerability per kelurahan (Perka BNPB 2/2012).
- **M2:** our own Sentinel-1 flood mask, validated against past events.
- **M3 ✅:** history and compare tabs; area drawing; tablet and mobile layouts.
- **M4:** launch polish.
