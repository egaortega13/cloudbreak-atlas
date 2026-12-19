# CLAUDE.md

**Cloudbreak Atlas**: a near real-time flood monitor for Jabodetabek, built as a spatial-data-engineering portfolio project.

Internal names stay `floodlens` (Python package, CLI) and the existing bucket names; only user-facing text says Cloudbreak Atlas.

## Source of truth
- **[PRD.md](PRD.md)** holds goals, scope, data sources, architecture, method, dashboard requirements and milestones. Read it first.
- When a decision changes, update PRD.md (and its Decision log) in the same change.
- Only build the current milestone. Stretch items wait until M4 is done.

## Coding conventions
- **Ponytail skill** (`.claude/skills/ponytail`, level `full`): the smallest complete change, no speculative abstractions, no new dependency for a few lines, one small test for non-trivial logic.
- APEX styling was dropped. Do not look for it.
- **Python:** uv, ruff (lint + format), mypy, pytest. Package `src/floodlens`, a single CLI `python -m floodlens <task>`, called by both Airflow and GitHub Actions. Never put logic in DAG files or workflow YAML.
- **SQL:** dbt-duckdb, sqlfluff. Layers staging → intermediate → marts. Gold marts carry `method_version`.
- **Frontend:** TypeScript strict, ESLint, Prettier, vitest, Playwright. i18n through `web/src/i18n/{id,en}.json`, with Bahasa Indonesia as the default.
- **Method thresholds** live in `config/method/vN.yaml` with a reason for each value, never hard-coded.
- **Trust boundaries:** validate every external response with pandera at ingest. A failed check quarantines the partition; it is never published.
- **Secrets:** only in `.env` (git-ignored) or GitHub secrets. Never commit data files over 5 MB.

## Hardware limits (design for these)
- 16 GB RAM (cap Docker/WSL2 at 8 GB) and an RTX 3060 6 GB.
- **100 GB disk maximum.** Never download full Sentinel-1 scenes: read AOI windows from COGs.

## Design rules (dashboard)
- The full spec is in PRD §10. Key rules:
  - dark chrome `#0b0f14`–`#151b23`;
  - the blue→red hazard ramp only for hazard, status and severity;
  - tabular numerals;
  - map is the hero; centre is 2D only.
- Data age, confidence and the "not an official warning" disclaimer are always visible. When no satellite image exists, show it explicitly; never show an empty "safe" map.
- Do not use official SIAGA labels for our derived status (PRD §9.3).

## Skills and tools
- `frontend-design`: layout and spatial UI shell.
- `dashboard-design`: KPIs, charts, empty and stale states.
- `dataviz`: palette and colour-vision check.
- `impeccable`: critique and polish pass (M3).
- **Context7:** fetch current docs for MapLibre GL JS, pmtiles, terra-draw, ECharts, dbt-duckdb and Airflow 3 before writing code against them. It needs `/mcp` auth.
- Process skills: `superpowers:writing-plans` before each milestone, then test-driven development.
