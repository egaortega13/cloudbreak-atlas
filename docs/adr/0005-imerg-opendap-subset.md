# 0005. Satellite rain as an OPeNDAP area subset

Status: Accepted (2026-12-19)

## Context

The planned rain source, JAXA GSMaP, went offline on 2026-11-18 with no restart date. NASA GPM IMERG Early is the replacement: half-hourly, 0.1°, published a median 4.6 hours (maximum 4.9) after each half-hour ends, measured over 100 granules. Each global granule is an HDF5 file many megabytes in size, and the area of interest is 10 × 10 cells.

## Decision

Read IMERG Early through NASA's Cloud OPeNDAP service as an area subset returned as CSV: about 1 KB and 2 seconds per half-hour, with no HDF5 library. All rain goes through one adapter (`floodlens.ingest.rain`) with one bronze schema and a provider switch in config. Each run looks back 32 hours and fetches only the half-hours it does not have yet, because NASA publishes them out of order.

## Consequences

- The hourly job stays fast and light.
- The newest 5 hours never have rain. The dashboard says "belum tersedia" (not yet available) rather than showing 0 mm, and the rain number uses the newest complete 3 hours within an 8-hour limit.
- Switching providers again touches one adapter, not dbt or the web app.
