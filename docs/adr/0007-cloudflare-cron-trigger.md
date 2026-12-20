# 0007. Hourly runs triggered by a Cloudflare Worker cron

Status: Accepted (2026-12-20)

## Context

The hourly workflow had a GitHub `schedule` trigger at minute 17. In this repository it never fired: all 20 runs up to 2026-12-20 were manual dispatches, and `push` events did not start workflows either, although Actions was enabled and the workflow active. Manual `workflow_dispatch` calls through the API always worked. GitHub's cron is also documented to start 5–30 minutes late and to stop after 60 idle days.

## Decision

A Cloudflare Worker with a free Cron Trigger (`17 * * * *`) calls GitHub's `workflow_dispatch` API for `hourly.yml`. It authenticates with a fine-grained token limited to this repository and to Actions read and write, stored as a Cloudflare secret. The Worker entry only calls `dispatchHourly`, which is unit-tested and throws on any response other than 204. `hourly.yml` keeps only `workflow_dispatch`.

## Consequences

- The hourly run no longer depends on GitHub's scheduler, and the 60-day keepalive step is gone.
- One more secret to rotate: when the token expires, the Worker run fails in Cloudflare's logs, and the README's data badge turns red after 3 hours without a new run.
- The token can start workflows in this repository and nothing else.
