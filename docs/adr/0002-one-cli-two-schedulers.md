# 0002. One CLI, called by GitHub Actions and by local Airflow

Status: Accepted (2026-12-19)

## Context

Two kinds of work exist. The hourly update is light and must run with the laptop off. Static layers, event backfills, the radar flood method and validation are heavy (a U-Net, gigabytes of rasters) and run on demand. Airflow shows orchestration skill but cannot run 24/7 for free.

## Decision

All logic lives in one Python package with one command line, `python -m floodlens <task>`. GitHub Actions calls `hourly`. Airflow 3 in Docker (LocalExecutor, Postgres, capped at 6.5 GB of memory) calls the heavy tasks. DAG files and workflow YAML hold no logic, and a test parses every DAG to check each task is a CLI call.

## Consequences

- The same code runs in CI, in Actions, in Airflow and on the command line, so a task can be debugged without either scheduler.
- Airflow is honest about its role: the README says it is not running in public.
- Two schedulers to configure. The hourly one later moved behind a Cloudflare cron ([ADR 0007](0007-cloudflare-cron-trigger.md)); the CLI did not change.
