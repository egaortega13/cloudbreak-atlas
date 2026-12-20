# 0006. Radar flood mask chosen by validation: GFM stays

Status: Accepted (2026-12-19)

## Context

Sentinel-1 radar sees through clouds but passes over Jabodetabek only every 8 days (median, measured), and it cannot see water between buildings. Three flood masks were candidates: an Otsu change-detection baseline, a U-Net trained on Sen1Floods11, and Copernicus GFM. Picking one by preference, or by agreement with GFM (itself a candidate), would not be evidence.

## Decision

Choose in two stages. First, score Otsu and the U-Net per pixel on the 90 hand-labelled Sen1Floods11 test chips (CSI: U-Net 0.665, Otsu 0.398). Second, score all three per kelurahan on four replayed Jabodetabek floods, in open kelurahan only. Pooled F1 was U-Net 0.052, GFM 0.051 and Otsu 0.047: a tie under the 0.01 rule, so method v1 keeps GFM, the proven product. GFM is ignored in kelurahan that are at least half built-up.

## Consequences

- The choice is reproducible from `docs/validation/` and shown on the site's Method tab.
- Only 11 truth kelurahan fell in open land, so the methods are not yet distinguishable; the report says so.
- Radar confirms and archives floods; rain, gauges and reports carry the hour-by-hour status.
