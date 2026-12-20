# 0001. Parquet lake on R2, transformed by dbt-duckdb, not PostGIS

Status: Accepted (2026-12-19)

## Context

The pipeline runs every hour, and the developer's laptop is often off. A spatial database such as PostGIS needs a server that is always up, and free hosting does not include one. The data is small: 1,505 kelurahan, a few sources, one row per kelurahan per hour.

## Decision

Store everything as Parquet files in a bronze, silver and gold layout on Cloudflare R2 (local disk in development). Transform with dbt-duckdb, using DuckDB's spatial extension, inside whatever job is running: GitHub Actions, Airflow or CI. Gold marts carry `method_version`. DuckDB and dbt read and write R2 directly with the `r2://` scheme.

## Consequences

- No server to keep alive, and storage stays inside R2's free 10 GB.
- Every run is a plain process, so tests, CI and the hourly job run the same SQL.
- Queries run on files, not on a database: there are no indexes, and concurrent writers have to be kept apart (one hourly job at a time, per `concurrency` in the workflow).
- dbt gives tested SQL and lineage that reviewers recognise.
