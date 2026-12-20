# 0008. A public replay seed for reproducing an event

Status: Accepted (2026-12-20)

## Context

A backfill replays a past flood hour by hour, exactly as the live pipeline would have run. Doing it from scratch needs free Earthdata and Copernicus GFM accounts, about 1 GB of static downloads and a few hours. The launch goal is that an outside reader can reproduce one event with `docker compose up` and the README alone.

## Decision

Publish one event's input tables as a public seed: the 2025-03 Bekasi flood's bronze and static Parquet files, 4.8 MB, at `https://cloudbreak-atlas.pages.dev/data/seed/2025-03.tar.gz`. `python -m floodlens seed 2025-03` downloads it, refuses it unless its sha256 matches the pin in `config/seeds.yaml`, and extracts it with Python's safe "data" filter. The `reproduce_event` Airflow DAG then replays the event with dbt and runs `check-event`, which compares the result with the published `docs/validation/metrics.csv`.

## Consequences

- Reproducing needs no accounts and no secrets; it exercises the same dbt models and status rules as the live site.
- The ingest step is not reproduced from the seed; it stays documented for readers with accounts.
- The seed redistributes open data with attribution (HDX CC BY-IGO, WorldPop CC BY 4.0, PetaBencana CC BY-NC 4.0 with location, time, depth and link only, Copernicus and NASA open data). Changing the bronze schema means rebuilding and re-pinning the seed.
