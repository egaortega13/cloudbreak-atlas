# Cloudbreak Atlas

An hourly flood monitor for the 1,505 kelurahan and desa of Jabodetabek, built from open satellite, gauge and crowd data.

[![data](https://img.shields.io/endpoint?url=https://cloudbreak-atlas.pages.dev/badge/data)](https://cloudbreak-atlas.pages.dev)
[![ci](https://github.com/egaortega13/cloudbreak-atlas/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![data licences](https://img.shields.io/badge/data-open%20licences-3e63dd)](#sources-and-licences)

**Live site:** https://cloudbreak-atlas.pages.dev

![The 1 January 2020 flood replayed hour by hour: kelurahan across north Jakarta and Bekasi turn orange as crowd reports arrive](docs/media/demo.gif)

> **Not an official warning.** For official information, follow BPBD DKI Jakarta and BMKG.

## What it does

- Every hour it combines NASA satellite rainfall, BPBD river and floodgate levels, PetaBencana crowd reports, BMKG nowcast warnings and Copernicus Sentinel-1 flood maps.
- For each kelurahan it shows a flood status, how confident that status is, and how old each source is. A missing satellite image is shown as missing, never as "safe".
- It replays four past floods hour by hour and publishes how it did, misses included. In January 2020 its rain watch came up a median 3.7 hours before the first crowd report in a kelurahan; kelurahan known only from news reports were not flagged in any event ([validation report](docs/validation/report.md)).
- It runs on free tiers only: GitHub Actions, Cloudflare R2, Pages and Workers. The dashboard is in Bahasa Indonesia by default, with English available.

## Reproduce a real flood in one command

You need Docker with Compose 2.24 or newer and about 8 GB of memory for Docker. No accounts or API keys: the run downloads a 4.8 MB public seed of the March 2025 Bekasi flood (raw source data plus the kelurahan layers), checks its sha256, and replays it.

On Linux, run `echo "AIRFLOW_UID=$(id -u)" > .env` inside the clone before `docker compose up`, so files written to `data/` belong to you.

```bash
git clone https://github.com/egaortega13/cloudbreak-atlas.git && cd cloudbreak-atlas
docker compose up -d
docker compose exec airflow-scheduler airflow dags unpause reproduce_event
docker compose exec airflow-scheduler airflow dags trigger reproduce_event
```

Airflow needs a minute after `up -d` to read the DAGs: if `unpause` answers that the DAG is not found, wait and run it again.

Open http://localhost:8080 (login `airflow` / `airflow`) and watch `reproduce_event`. Its three tasks turn green in turn: `seed`, `backfill` (72 hourly runs of the dbt pipeline) and `check_event`. The last one compares the replayed scores with the published ones and logs `reproduced: matches docs/validation/metrics.csv`; any difference fails the task. The first start builds the Airflow image, which takes a few minutes. The replay took 26 minutes in Docker Desktop on Windows; the `uv run` route below takes about 7.

Without Docker, with [uv](https://docs.astral.sh/uv/) and Python 3.12:

```bash
uv sync
uv run python -m floodlens seed 2025-03
uv run python -m floodlens backfill 2025-03 --replay-only
uv run python -m floodlens check-event 2025-03
```

`seed` refuses to overwrite an existing `data/events/2025-03`; delete that folder to run it again. The full ingest path, from the live sources, is in [Local development](#local-development) and needs your own free accounts.

## Architecture

```mermaid
flowchart LR
  src["Sources: IMERG, BPBD gauges,<br/>PetaBencana, BMKG, GFM"] --> ingest["Ingest<br/>Python CLI + pandera checks"]
  ingest --> bronze[("Bronze Parquet<br/>hourly partitions")]
  bronze --> silver["dbt-duckdb<br/>silver"] --> gold["Gold marts<br/>+ method_version"]
  gold --> publish["Publish<br/>JSON + PMTiles"] --> r2[("Cloudflare R2")]
  r2 --> pages["Cloudflare Pages<br/>+ Functions: /data, /badge"] --> browser["Browser<br/>React + MapLibre"]
  cron["Cloudflare Worker cron<br/>every hour"] -->|workflow_dispatch| gha["GitHub Actions<br/>hourly"]
  gha -. "python -m floodlens hourly" .-> ingest
  airflow["Local Airflow 3<br/>backfill, SAR masks, validation"] -. "python -m floodlens task" .-> ingest
```

The full design is in [PRD.md §8](PRD.md#8-architecture).

## Engineering highlights

- **A lake, not a database.** Hourly Parquet partitions on R2, transformed by dbt-duckdb, so the whole stack runs free and fits on a laptop ([ADR 0001](docs/adr/0001-parquet-lake-duckdb-dbt.md)).
- **One CLI, two schedulers.** GitHub Actions and Airflow both call `python -m floodlens <task>`; no workflow or DAG file holds logic ([ADR 0002](docs/adr/0002-one-cli-two-schedulers.md)).
- **Bad data never ships.** Every external response is validated with pandera at ingest; a failed check quarantines the partition instead of publishing it.
- **The model was chosen by validation, not by taste.** Otsu change detection, a U-Net and Copernicus GFM were scored on the same floods; they tied, so the simplest one stays ([ADR 0006](docs/adr/0006-sar-mask-chosen-by-validation.md)).
- **It notices when it stops.** A Cloudflare cron triggers the hourly run, and the data badge above is computed from the latest output on each request, so it turns red three hours after the pipeline stalls ([ADR 0007](docs/adr/0007-cloudflare-cron-trigger.md)).
- **Anyone can check the numbers.** The public replay seed reproduces the published validation scores without accounts ([ADR 0008](docs/adr/0008-public-replay-seed.md)).

All eight decisions are in [docs/adr/README.md](docs/adr/README.md).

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
| `reproduce_event` | seed → backfill --replay-only → check-event, from the public seed |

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
