# Architecture decision records

Each record states one decision, why it was made, and what it costs. The running log of smaller decisions is [PRD §15](../../PRD.md#15-decision-log).

| # | Decision | Date |
|---|---|---|
| 0001 | [Parquet lake on R2, transformed by dbt-duckdb, not PostGIS](0001-parquet-lake-duckdb-dbt.md) | 2026-12-19 |
| 0002 | [One CLI, called by GitHub Actions and by local Airflow](0002-one-cli-two-schedulers.md) | 2026-12-19 |
| 0003 | [Static site with a same-origin proxy for data](0003-static-site-same-origin-proxy.md) | 2026-12-19 |
| 0004 | [Rule-based status in our own words, never SIAGA labels](0004-own-status-vocabulary.md) | 2026-12-19 |
| 0005 | [Satellite rain as an OPeNDAP area subset](0005-imerg-opendap-subset.md) | 2026-12-19 |
| 0006 | [Radar flood mask chosen by validation: GFM stays](0006-sar-mask-chosen-by-validation.md) | 2026-12-19 |
| 0007 | [Hourly runs triggered by a Cloudflare Worker cron](0007-cloudflare-cron-trigger.md) | 2026-12-20 |
| 0008 | [A public replay seed for reproducing an event](0008-public-replay-seed.md) | 2026-12-20 |
