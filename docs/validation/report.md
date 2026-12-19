# Validation report: method v1 (M2)

How well does Cloudbreak Atlas flag the kelurahan that actually flooded? And which satellite flood mask should the live site use? This report answers both from four past Jabodetabek floods, replayed hour by hour. Method: [docs/method.md](../method.md) and PRD §9.1 and §9.4. Raw tables are in this folder.

**Short answer.** The hourly status catches most kelurahan where people reported flooding, with few false alarms. But it catches **none** of the 52 kelurahan known only from news reports, so outside crowd-report areas it is close to blind. The three satellite masks cannot be told apart on the open land where radar works: too few flooded kelurahan there have a confirmed record. GFM therefore stays the live mask (`sar_mask: gfm`).

## Events and passes

| Event | Status window (WIB) | Sentinel-1 pass (UTC) | Track | AOI assessed |
|---|---|---|---|---|
| 2020-01 New Year flood | 31 Dec 2019 00:00 – 4 Jan 2020 00:00 | 2 Jan 2020 11:15 | asc 98 | 67 % |
| 2021-02 February flood | 19 Feb 00:00 – 23 Feb 2021 00:00 | 21 Feb 2021 22:33 | desc 47 | 67 % |
| 2025-03 Bekasi flood | 3 Mar 00:00 – 6 Mar 2025 00:00 | 3 Mar 2025 22:25 | desc 149 | 6 % |
| 2026-01 January floods | 17 Jan 00:00 – 1 Feb 2026 00:00 | 18 Jan and 30 Jan 2026 11:15 | asc 98 | 67 % |

"AOI assessed" is the share of the 20 m grid that the pass covers outside built-up land and permanent water. Pixels above 15 m HAND stay assessed but can never be flood. The 2025 pass covers only a sliver of eastern Bekasi, so it scores no kelurahan.

## Truth

Each event's truth is the set of kelurahan with a PetaBencana crowd report in the window, plus kelurahan named as flooded in reviewed BPBD-quoted news (source list: [truth/README.md](truth/README.md)). It holds kelurahan codes, times and counts only.

| Event | Truth kelurahan | With reports | Named in news | News only |
|---|---|---|---|---|
| 2020-01 | 122 | 118 | 6 | 4 |
| 2021-02 | 171 | 168 | 15 | 3 |
| 2025-03 | 59 | 34 | 26 | 25 |
| 2026-01 | 36 | 16 | 21 | 20 |

A kelurahan outside the truth set is **"no evidence found", not "dry"**. Large floods leave many affected places unreported, so false-alarm counts below are upper bounds.

## Stage 1: Sen1Floods11 test split (per pixel)

90 hand-labelled test chips. GFM is not part of this dataset.

| Method | Precision | Recall | F1 | CSI |
|---|---|---|---|---|
| Otsu change detection | 0.548 | 0.593 | 0.570 | 0.398 |
| U-Net (ResNet-34, VV/VH) | 0.825 | 0.774 | 0.799 | **0.665** |

On the data it was trained for, the U-Net is clearly better.

## Stage 2: local events (per kelurahan)

This stage scores only kelurahan that are mostly open land (built-up share < 50 %) and that every method observed on at least half of that land. Radar cannot see water between buildings, so built-up kelurahan are left out by design. A kelurahan is flagged when at least 5 % and at least 1 ha of its observed area is flooded.

| Event | Kelurahan scored | Truth among scored | F1 Otsu | F1 U-Net | F1 GFM |
|---|---|---|---|---|---|
| 2020-01 | 234 | 3 | 0.047 | 0.043 | 0.042 |
| 2021-02 | 235 | 6 | 0.066 | 0.059 | 0.080 |
| 2025-03 | 0 | – | – | – | – |
| 2026-01 | 234 | 2 | 0.034 | 0.056 | 0.039 |
| **All** | **703** | **11** | **0.047** | **0.052** | **0.051** |

"All" sums the events, so it counts kelurahan-event pairs. Only 11 confirmed flooded kelurahan fall on open land the passes saw. Crowd reports come from dense neighbourhoods, which are exactly where radar does not assess. With 11 positives, the three F1 scores sit within 0.01 of each other, which the selection rule treats as a tie. The rule keeps GFM in a tie, so **v1 uses GFM**. Recall differs more than F1: Otsu 0.73, GFM 0.64, U-Net 0.27. The U-Net flags far fewer kelurahan.

### Agreement with GFM (per pixel, reported, not used to choose)

| Event | Otsu CSI vs GFM | U-Net CSI vs GFM |
|---|---|---|
| 2020-01 | 0.49 | 0.05 |
| 2021-02 | 0.63 | 0.03 |
| 2026-01 (18 Jan / 30 Jan) | 0.51 / 0.54 | 0.03 / 0.02 |

Otsu and GFM largely agree, including on the flooded paddies of northern Bekasi and Karawang. The U-Net does not. The masks are aligned (no shift or flip improves the overlap). The U-Net was trained to find **water**, not **new** water: it marks the seasonal coastal fishponds, which the permanent-water mask keeps because they are not wet 80 % of the time, and it misses most flooded paddies. That is a domain gap. Sen1Floods11 chips come from other countries and from GEE σ⁰ at 10 m; here the input is Planetary Computer RTC γ⁰.

## Hourly status, replayed

Each event was replayed hour by hour with method v1 (GFM ignored in kelurahan that are mostly built up), using IMERG Early rain (held back 5 h, its publication delay) and PetaBencana reports. No hour could see data from its future. "Flagged" means the kelurahan reached "Indikasi banjir" at any hour of the window.

| Event | Truth | Flagged | Hit rate | Hit rate, news only | Precision | False alarms | Lead time |
|---|---|---|---|---|---|---|---|
| 2020-01 | 122 | 207 | 0.951 | 0.000 (4) | 0.560 | 0.066 | 3.7 h (37) |
| 2021-02 | 171 | 232 | 0.982 | 0.000 (3) | 0.724 | 0.048 | — (0) |
| 2025-03 | 59 | 36 | 0.576 | 0.000 (25) | 0.944 | 0.001 | 7.5 h (24) |
| 2026-01 | 36 | 116 | 0.444 | 0.000 (20) | 0.138 | 0.068 | 18.7 h (2) |

- **Hit rate is partly circular.** A crowd report both raises the status and makes a kelurahan part of the truth. High hit rates in 2020 and 2021 mostly show that reports reach the map.
- **The news-only hit rate is the independent check, and it is zero.** No kelurahan known only from news reached "Indikasi banjir" in any event. Without a crowd report, the status depends on the satellite flag. GFM does not assess built-up land, and the one pass may come a day or more after the flood began.
- **Lead time** runs from the start of the rain watch ("Waspada hujan") that was still active in the hour before the first report, to that report. The number of kelurahan behind each median is in brackets. In 2021, no watch was active in the hour before any first report.
- **False alarms** are mostly the satellite flag on open land with no report (see Truth).

## The choice

`config/method/v1.yaml` sets `sar_mask: gfm`, and the live pipeline runs v1. The decision is in PRD §15 (2026-12-19).

The live GFM evidence is not quite the GFM scored in Stage 2. Live, GFM is ignored in kelurahan whose built-up share is 50 % or more, the same open-land rule as Stage 2, because radar cannot see water between buildings. But the live fractions are GFM's own, without our HAND and permanent-water exclusions, so live GFM can flag slightly more than the GFM in the Stage 2 table.

## Limitations

1. **Sparse open-area truth.** Crowd reports and news cover dense neighbourhoods. Only 11 truth kelurahan fall where radar can see, which is too few to rank the masks.
2. **Negatives are "no evidence found".** Precision is a lower bound and the false-alarm rate an upper bound.
3. **U-Net domain shift.** It was trained on 10 m GEE σ⁰ chips from other floods and runs here on Planetary Computer RTC γ⁰. It also has no notion of "new" water.
4. **The 2025 pass covers 6 % of the AOI,** so 2025 contributes nothing to the satellite comparison.
5. **The replay has no historical BMKG warnings or gauge readings,** so watch status comes from rain alone.

## Next (M3 candidates)

- Make the U-Net change-aware: subtract water that the U-Net finds in the dry-season reference, as Otsu does.
- Get independent truth on open land, such as BPBD Kabupaten Bekasi and Karawang district lists or Copernicus EMS rapid-mapping delineations, so the three masks can be ranked.
- Look at why news-only kelurahan get no signal at all: dense urban floods need a source other than radar (gauges, warnings).

Files: `sar_stage1_sen1floods11.csv`, `sar_stage2_local.csv`, `sar_gfm_agreement.csv`, `metrics.csv`, `truth/`.
