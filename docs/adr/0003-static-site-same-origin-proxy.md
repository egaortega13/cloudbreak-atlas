# 0003. Static site with a same-origin proxy for data

Status: Accepted (2026-12-19)

## Context

The dashboard reads small JSON files and PMTiles vector tiles that the hourly job writes to R2. R2's free public URLs live on `*.r2.dev`, which Telkomsel's "Internet Baik" filter blocks, so many Indonesian phone users could not load the data. BPBD's water-level site also refuses connections from GitHub's runners.

## Decision

Host the web app on Cloudflare Pages. Serve data and tiles from the site's own origin through Pages Functions with an R2 binding (`/data/*`, `/static/*`, with HTTP Range support for PMTiles). A second function relays the BPBD page (`/bpbd/waterlevel`, 5-minute edge cache) for the hourly job.

## Consequences

- No CORS, nothing blocked by ISP filters, and no cost.
- The free tier allows 100,000 function requests a day; a viral day could hit it. A custom R2 domain is the fallback.
- The kelurahan boundaries ship as one static PMTiles file, and the hourly status is joined in the browser by code, so tiles are never rebuilt hourly.
