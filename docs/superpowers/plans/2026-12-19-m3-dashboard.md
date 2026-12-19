# M3 — Full Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the single-hour "Now" page into the full §10 dashboard. It gets:
- a 7-day hourly timeline with a scrubber;
- a user-drawn or picked AOI that drives the KPIs and right-rail charts;
- linked highlighting between alerts and the map;
- a History tab over the four validation events;
- a Compare tab (two moments, swipe map, KPI deltas);
- tablet and mobile layouts.

It finishes with an impeccable critique pass.

**Architecture:**
- **Python publish step.** The hourly job gains two files: `timeline.json` (last 168 gold partitions plus bronze rain, gauges, reports and GFM passes) and `places.json` (name, kecamatan, kab/kota, centroid and HAND per kelurahan). A local CLI writes one static event file per validation event from its replay lake into `web/public/events/`.
- **Web app.** The timeline is the only source of hour-dependent state: map fill, map points, KPIs, charts and alerts are all pure functions of `(timeline, hourIndex, aoiCodes)`. Those functions are vitest-tested, and the components only render their output.
- **Compare tab.** It mounts two synced MapLibre maps, the second clipped by a swipe slider.

**Tech Stack:** Python 3.12/uv, DuckDB, pytest; React 19 + TypeScript strict, MapLibre GL 6, pmtiles; new dependencies `echarts` (modular imports), `terra-draw` and `terra-draw-maplibre-gl-adapter`; vitest, Playwright.

**Spec:** [PRD.md](../../../PRD.md) §3, §4 (anti-goals), §8 (serving detail), §9.3, §10 (all), §12 M3, and the decision-log rows of 2026-12-19 for M3 (Compare = two moments; change-aware U-Net moved to Stretch).

## Global Constraints
- One CLI, `python -m floodlens <task>`; no logic in DAG files or workflow YAML.
- Dashboard rules (PRD §10.5):
  - dark chrome `#0b0f14`–`#151b23`, hairline borders;
  - tabular numerals for every figure, coordinate and timestamp;
  - the blue → cyan → yellow → orange → red ramp **only** for hazard, intensity, status and severity;
  - no rainbow palettes, no radial gauges;
  - warm/red only for confirmed floods and active breaches.
- Always visible on every tab that shows a map:
  - data-age chips per source;
  - the confidence legend;
  - the disclaimer "Bukan peringatan resmi / Not an official warning", with links to BPBD DKI and BMKG;
  - the attributions (PetaBencana, BMKG, Copernicus, NASA GPM IMERG, OSM, EOX).
- No empty "safe" map: an hour without data, an AOI without kelurahan, or a missing rain value is shown as "no data" (`—`, hatched or "belum tersedia"), never as 0 or "Tidak ada indikasi".
- Status never by colour alone (icon + text). WCAG AA contrast. Every control is keyboard-reachable. Touch targets ≥ 44 px below 768 px.
- Our status vocabulary only (§9.3); official siaga only for gauges, as published by BPBD.
- i18n through `web/src/i18n/{id,en}.json` only. Bahasa Indonesia is the default; every new key exists in both files.
- The centre stays 2D (no pitch, no terrain).
- No personal data from crowd reports: only location, time, depth and source link.
- No data file over 5 MB in git. Event files must each stay under 5 MB (tested).
- Before writing code against ECharts, terra-draw or MapLibre, read their current docs. Context7 needs `/mcp` auth here, so read them through the `web-fetch` agent.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; author `69756658+egaortega13@users.noreply.github.com`.
- Never rewrite `web/src/components/MapView.tsx` line endings wholesale (CRLF locally). Run `npx prettier --write` only on files you change.

## Data contracts

**`timeline.json`** (live: `dist/public/timeline.json`, synced to R2 `data/`). Event files carry the same structure.
```
{
  "method_version": "v1",
  "generated_at": "2026-12-19T13:00:00Z",
  "start": "2026-12-12T14:00:00Z",          // hour 0 = start; hour i = start + i h; last hour = run_ts
  "hours": 168,
  "status":    [ {"<code>": [status, confidence]} | null ],  // per hour; only status>0 or confidence!=1 (absent = [0,1]); null = no gold run that hour
  "reports6h": [ {"<code>": n} | null ],                     // gold report_count_6h > 0; null as above
  "rain": {
    "cells": ["106.85,-6.25", ...],         // IMERG cell centre "lon,lat" (2 dp), as stg_kelurahan computes it
    "mm10":  [ [int|null, ...] ]            // per hour, per cell: rain in the hour ending at that hour, tenths of mm; null = no IMERG data yet
  },
  "gauges":  [ {"id","name","lon","lat","readings": [[iso, level_cm|null, siaga|null]]} ],
  "reports": [ {"time","lon","lat","depth_cm","url"} ],
  "passes":  [ iso, ... ]                   // distinct GFM acquisition times in the window
}
```
An event file `web/public/events/<id>.json` = a timeline over the event's status window, plus `"event": {"id","name","window_start","window_end"}`. `web/public/events/index.json` = `[{"id","name","window_start","window_end","passes":[iso]}]`.

**`places.json`** (`dist/public/places.json`): `{"kelurahan": {"<code>": [name, kecamatan, kabkota, lon, lat, hand_m|null]}}`.

A kelurahan's rain cell is computed in the browser from its centroid, with the same formula as `stg_kelurahan`: `floor(x*10)/10 + 0.05`, to 2 dp.

## Review Focus
1. **An hour with no gold run** (a cron skip, or an outage) inside the 7-day window. Scrubbing to it shows "Tidak ada data jam ini / No data for this hour": a hatched map, KPIs `—`, and a gap in the charts, never "Tidak ada indikasi". Tests: `test_timeline_missing_hour_is_null` (Task 1), `statusAt returns null for a missing hour` + Playwright `scrub to a missing hour shows no-data` (Tasks 3, 6).
2. **An AOI with no kelurahan** (a tiny box, or a box over the sea). KPIs show `—` and the charts show "Tidak ada kelurahan di area ini", not zeros. Tests: `aoiCodes on an empty box`, `kpisAt with no codes` (Task 3), Playwright in Task 7.
3. **Rain not yet arrived** (IMERG Early lags ~5 h, so the last hours have no rain). Bars are absent and labelled "belum tersedia", not 0 mm; `rain3hMax` is null when any of the 3 hours is missing. Tests: `test_timeline_rain_null_when_missing` (Task 1), `rainSeries keeps null` (Task 3).
4. **Gauge readings with a null level or siaga.** Lines break instead of dropping to 0, and an unknown siaga is drawn grey. Tests: `gaugeSeries keeps gaps` (Task 3), the chart-option test in Task 5.
5. **Mobile 375 px.** Every interactive control is ≥ 44 × 44 px, and the scrubber stays reachable above the bottom sheet. Test: Playwright `touch targets ≥ 44 px at 375` (Task 10).

---

### Task 0: PRD and plan

**Files:** Modify `PRD.md`; Create `docs/superpowers/plans/2026-12-19-m3-dashboard.md` (this file).

- [ ] **Step 1: Update PRD.md.**
  - §10.2: define Compare as "two moments (an hour from the 7-day window or from a past event, A and B), a swipe map, and KPI deltas B − A".
  - §8 Serving detail: name `timeline.json`, `places.json` and the static `web/public/events/` files.
  - §12 Stretch row: add "change-aware U-Net (new water, not seasonal ponds)".
  - §15: one row per decision in this plan:
    - the Compare definition;
    - U-Net moved to Stretch;
    - event files as static assets;
    - satellite extent polygons live-only;
    - BMKG warnings live-only in past hours;
    - gauges not filtered by AOI.
  - Status line: M3 in progress.
- [ ] **Step 2: Commit** `docs(m3): plan full dashboard; prd decisions`.

### Task 1: `timeline.json` and `places.json` in the hourly publish

**Files:**
- Create `src/floodlens/publish/timeline.py`.
- Modify `src/floodlens/publish/now.py` (`write_public` adds both files).
- Test `tests/test_timeline.py`.

**Interfaces:**
- Produces:
  - `build_timeline(con, settings, start: datetime, end: datetime) -> Json` (hours `start..end` inclusive, hourly; the contract above);
  - `build_places(con, settings) -> Json`;
  - `HOURS = 168`;
  - `write_public` writes `timeline.json` (start = `run_ts - 167 h`) and `places.json`.

- [ ] **Step 1: Write the failing tests** on the fixture lake (`seed_lake`), running `run_dbt` for `run_ts` and `run_ts - 2 h` but not `run_ts - 1 h`:
  - `test_timeline_missing_hour_is_null`: `tl["status"][1] is None` and `tl["reports6h"][1] is None`; hours 0 and 2 are dicts.
  - `test_timeline_status_matches_gold`: hour 2 has `"31.71.01.1002": [2, …]` (the same status as `test_dbt_build_on_fixture_lake`), and codes with `[0, 1]` are absent.
  - `test_timeline_rain_null_when_missing`: a cell with no rain row in an hour gives `None`; a half-hour pair 4.0 + 1.0 mm in the hour ending at `h` gives `50`.
  - `test_timeline_gauges_keep_nulls`: a reading with `level_cm` NaN serialises as `null`; the readings are time-ordered.
  - `test_timeline_has_no_personal_fields`: report keys are exactly `{"time","lon","lat","depth_cm","url"}`.
  - `test_places_rows`: `places["kelurahan"]["31.71.01.1001"][:3]` equals the fixture's name, kecamatan and kabkota; `hand_m` is `None` when `static/kelurahan_hand.parquet` is absent.
  - `test_write_public_writes_timeline`: `dist/public/timeline.json` exists and `hours == 168`.
- [ ] **Step 2: Run** `uv run pytest tests/test_timeline.py -q`. Expected: FAIL, the module is missing.
- [ ] **Step 3: Implement.**
  - **Gold:** find the partitions with DuckDB `glob()`, one pattern per UTC day the window touches (`gold/kelurahan_status/run_ts=YYYYMMDD*/part.parquet`). Never glob the whole mart, because its partition count grows forever. Read with `hive_partitioning = false` and filter on the `run_ts` column.
  - **Rain:** take bronze `rain` (newest ingest per `obs_start, cell`), sum the half-hours with `obs_end` in `(h − 1 h, h]`, and scale to tenths of a mm. A cell-hour with no non-null half-hour is `null`.
  - **Gauges, reports and passes:** take them from bronze (`bpbd_gauges`, `petabencana_reports`, `gfm_kelurahan.acquired_at`), filtered to the window and deduplicated like `_inputs`.
  - **HAND:** `hand_m` comes from the static `kelurahan_hand` table when present.
- [ ] **Step 4: Run** the same command. Expected: PASS. Then run `uv run pytest -q`; expected: all pass.
- [ ] **Step 5: Commit** `feat(m3): publish 7-day timeline and places`.

### Task 2: Kelurahan HAND, and the event files

**Files:**
- Create `src/floodlens/publish/events.py`.
- Modify `src/floodlens/__main__.py` (tasks `kelurahan-hand`, `publish-events`).
- Modify `src/floodlens/process/sar_masks.py` (function `kelurahan_hand`).
- Test `tests/test_events_publish.py`.
- Data: `web/public/events/*.json`.

**Interfaces:**
- Consumes: `build_timeline` (Task 1); `load_events()` (`floodlens.events`); the HAND grid from `build-sar-masks`.
- Produces:
  - `kelurahan_hand(settings) -> pd.DataFrame` (`kelurahan_code`, `hand_m` = median HAND of the kelurahan's pixels, 1 dp), written to the lake `static/kelurahan_hand.parquet`;
  - `publish_events(out_dir: Path = Path("web/public/events")) -> list[Path]`.

- [ ] **Step 1: Write the failing tests.**
  - `test_kelurahan_hand_median`: on a 4 × 4 synthetic grid with two kelurahan, it returns medians `[2.0, 10.5]`.
  - `test_event_file_window`: for a seeded event lake, `hours == (window_end − window_start)/1 h + 1`, and the `event` keys match the config.
  - `test_event_index_lists_four`: `index.json` has the four ids, in config order.
  - `test_event_files_under_5mb`: every `web/public/events/*.json` is under 5 MB (this runs on the committed files).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement both functions.**
  - `publish_events` builds a `Settings` per event with `lake_root = data/events/<id>`, `method_version = "v1"`.
  - CLI wiring is one `elif` each.
- [ ] **Step 4: Run the CLI tasks.**
  1. `uv run python -m floodlens kelurahan-hand` (local lake).
  2. The same with `FLOODLENS_LAKE=r2://…` from `.env`, so the live publish sees `hand_m`.
  3. `uv run python -m floodlens publish-events`.
  4. Run the tests. Expected: PASS, and the four event files exist, each under 5 MB.
- [ ] **Step 5: Commit** `feat(m3): kelurahan hand and static event timelines`.

### Task 3: Web model: types, loaders and pure functions

**Files:**
- Create `web/src/timeline.ts`, `web/src/aoi.ts`, `web/src/kpis.ts`, `web/src/series.ts`.
- Modify `web/src/types.ts` and `web/src/data.ts`.
- Test `web/src/model.test.ts`.
- Fixtures: `web/tests/fixtures/data/{timeline.json,places.json}`, `web/tests/fixtures/events/{index.json,2020-01.json}`.

**Interfaces:**
- Produces:
  - **Types:** `Timeline`, `EventTimeline`, `EventMeta`, `Places`.
  - **Aoi:**
    ```ts
    type Aoi =
      | { kind: "all" }
      | { kind: "box"; ring: [number, number][] }
      | { kind: "kabkota"; name: string }
      | { kind: "kecamatan"; kabkota: string; name: string };
    ```
  - **Loaders:** `loadTimeline(): Promise<Timeline>` (`/data/timeline.json`), `loadPlaces(): Promise<Places>`, `loadEventIndex(): Promise<EventMeta[]>` (`/events/index.json`), `loadEvent(id): Promise<EventTimeline>`.
  - **timeline.ts:**
    - `hourTime(tl, i): Date`;
    - `statusAt(tl, i): Record<string, [StatusCode, Confidence]> | null`;
    - `reportsFc(tl, i): FeatureCollection` (reports with `time` in `(t − 6 h, t]`);
    - `gaugesFc(tl, i): FeatureCollection` (latest reading ≤ t per gauge, with `severity = siaga ? 4 − siaga : 0`);
    - `alertsAt(tl, i): Alert[]` (gauge siaga breaches at t, reports in the last 6 h, a pass within 24 h; same `Alert` shape and ids as `now.json`).
  - **aoi.ts:** `cellOf(lon, lat): string`, `pointInRing(p, ring): boolean`, `aoiCodes(places, aoi): string[]`.
  - **kpis.ts:**
    ```ts
    interface HourKpis {
      flagged: number | null;
      reports6h: number | null;
      rain3hMax: number | null;
      gaugeWorst: GaugeWorst | null;
      passAgeH: number | null;
    }
    ```
    plus `kpisAt(tl, i, codes): HourKpis`. `flagged` counts status ≥ 2, and gauges are not filtered by AOI.
  - **series.ts:**
    - `rainSeries(tl, codes): (number | null)[]` (mean over the distinct cells of the codes, in mm);
    - `affectedSeries(tl, codes): { indicated: (number | null)[]; watch: (number | null)[] }`;
    - `gaugeSeries(tl): { id: string; name: string; points: [number, number | null, number | null][] }[]`.

- [ ] **Step 1: Write the failing vitest cases** in `model.test.ts`, against a 4-hour fixture where hour 2 is `null` and the last hour's rain is `null`:
  - `statusAt returns null for a missing hour`.
  - `aoiCodes all returns every code`; `aoiCodes on an empty box returns []`; `aoiCodes kabkota filters by name`.
  - `kpisAt with no codes is all null except gaugeWorst`.
  - `kpisAt counts status>=2 inside the aoi only`.
  - `rain3hMax is null when one of 3 hours is null`.
  - `rainSeries keeps null`.
  - `gaugeSeries keeps gaps`.
  - `reportsFc keeps only the last 6 h`.
  - `alertsAt gauge breach has severity 4 - siaga`.
  - `cellOf matches stg_kelurahan` (`cellOf(106.8456, -6.2088) === "106.85,-6.25"`).
- [ ] **Step 2: Run** `cd web && npx vitest run src/model.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement the four modules.**
- [ ] **Step 4: Run** it. Expected: PASS. Then run `npx vitest run && npx eslint . && npx tsc -b`; expected: clean.
- [ ] **Step 5: Commit** `feat(m3): timeline, aoi and kpi model`.

### Task 4: Three-column shell, hour state and the scrubber

**Files:**
- Create `web/src/components/Scrubber.tsx`.
- Modify `web/src/App.tsx`, `web/src/components/{MapView,KpiStrip,AlertRail,Legend}.tsx`, `web/src/index.css`, the i18n files.
- Test: Playwright in `web/tests/smoke.spec.ts` (serve `timeline.json` and `places.json` fixtures).

**Interfaces:**
- Consumes: Task 3.
- Produces:
  - **App state:** `hour: number` (default = last hour), `aoi: Aoi` (default `{kind:"all"}`), `selected: string | null` (alert id or `kel:<code>`).
  - **MapView props:** `status: Record<…> | null`, `reports`, `gauges`, `satellite | null`, `aoi`, `selected`. `status === null` shows the no-data overlay.
  - **KpiStrip prop:** `kpis: HourKpis`.
  - **`<Scrubber timeline hour onHour />`**.

- [ ] **Step 1: Read** the current ECharts docs (modular `echarts/core`, the `dataZoom` and `markLine` options) via `web-fetch`.
- [ ] **Step 2: Write the failing Playwright tests.**
  - `scrubber starts at the latest hour`.
  - `arrow keys step one hour and the KPI updates` (fixture hour 1 has 1 flagged, hour 3 has 2).
  - `scrub to a missing hour shows no-data`: the text "Tidak ada data jam ini" is visible, and the `kpi-flagged` value reads `—`.
  - `pass ticks are marked`: an element `[data-testid=pass-tick]` exists.
- [ ] **Step 3: Run** `npx playwright test -g scrub`. Expected: FAIL.
- [ ] **Step 4: Implement.**
  - Layout: the 3-column grid at ≥ 1280 px; the scrubber spans the bottom.
  - The scrubber is a slim ECharts bar of hourly `indicated` counts. Its handle is keyboard-operable (`role="slider"`, arrows, Home/End, `aria-valuetext` = local WIB time). Satellite passes are ticks.
  - At the last hour the alert rail uses `now.json` alerts. At past hours it uses `alertsAt`, with a one-line note that BMKG warnings are live-only.
  - Satellite polygons show only at the last hour.
- [ ] **Step 5: Run** the full Playwright suite. Expected: all pass, including the existing tests (update their selectors only where the layout moved).
- [ ] **Step 6: Commit** `feat(m3): hourly scrubber drives map, kpis and alerts`.

### Task 5: Right rail: area chart and breakdown block

**Files:**
- Create `web/src/components/RightRail.tsx` and `web/src/charts.ts` (the option builders).
- Test: `web/src/charts.test.ts`, plus Playwright.

**Interfaces:**
- Consumes: `rainSeries`, `gaugeSeries`, `affectedSeries`; `places` for the `Filter by` options.
- Produces:
  - `areaChartOption(tl, codes, lang, hour): EChartsOption`: rain bars in mm plus gauge level lines; each line segment is coloured by that reading's siaga (1 red, 2 orange, 3 yellow, 4 blue, null grey); a vertical markLine at `hour`; one y-axis per chart, never two scales on one axis (rain and gauge level are two stacked grids sharing the time x-axis);
  - `breakdownOption(…)`;
  - `<RightRail timeline places codes hour lang onFilter />`.

- [ ] **Step 1: Run** the `dataviz` validator on the chart palette: `node <dataviz>/scripts/validate_palette.js "<siaga hexes>" --mode dark --surface #151b23`. Fix any FAIL, and record the hexes in `web/src/theme.ts`.
- [ ] **Step 2: Write the failing vitest cases.**
  - `area chart has two grids sharing x`.
  - `null rain stays a gap`.
  - `unknown siaga is grey`.
  - `markLine at the selected hour`.
- [ ] **Step 3: Write the failing Playwright test** `right rail shows the area chart and pill tabs`: switching the pills to "Hujan / Pos air" changes the chart; `Filter by` lists the kab/kota from the fixture.
- [ ] **Step 4: Implement.**
  - The pill tabs are `Area terdampak | Hujan / Pos air`. The "Area terdampak" view is a ranked list of kecamatan with indicated counts and 3 px share bars.
  - `Filter by` (kab/kota, source) sets the AOI (kab/kota) or a source filter.
  - Empty AOI: the empty state "Tidak ada kelurahan di area ini".
- [ ] **Step 5: Run** vitest and Playwright. Expected: PASS.
- [ ] **Step 6: Commit** `feat(m3): right rail area chart and breakdown`.

### Task 6: Linked highlighting and the popover

**Files:**
- Modify `web/src/components/MapView.tsx`, `web/src/components/AlertRail.tsx`.
- Create `web/src/components/Popover.tsx`.
- Test: Playwright.

**Interfaces:**
- Consumes: `selected`, `places`, the hour state.
- Produces: `<Popover>` rows of icon + label + value:
  - status;
  - confidence;
  - depth or level;
  - coordinates (5 dp, tabular);
  - HAND (`—` when null);
  - data age.

- [ ] **Step 1: Write the failing Playwright tests.**
  - `clicking an alert flies to it and opens its popover`: the popover shows the alert's coordinates.
  - `selected feature has a ring marker` (`[data-testid=ring-marker]`).
  - `clicking a kelurahan opens its popover with HAND`.
  - `Esc closes the popover and returns focus to the card`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - The ring marker is a MapLibre `Marker` with two concentric CSS rings, and no animation when `prefers-reduced-motion`.
  - The popover is translucent dark (`rgba(11,15,20,.88)`, hairline border).
- [ ] **Step 4: Run** Playwright. Expected: PASS.
- [ ] **Step 5: Commit** `feat(m3): linked highlighting and feature popover`.

### Task 7: AOI drawing and picker

**Files:**
- Create `web/src/components/AoiControl.tsx`.
- Modify `web/src/components/MapView.tsx`, `web/package.json` (`terra-draw`, `terra-draw-maplibre-gl-adapter`).
- Test: Playwright.

**Interfaces:**
- Consumes: `Aoi`, `aoiCodes`.
- Produces: `<AoiControl map places aoi onAoi />`:
  - **draw:** terra-draw `rectangle` mode; the result becomes `{kind:"box", ring}`;
  - **pick:** a kab/kota → kecamatan select;
  - **reset:** "Seluruh Jabodetabek".
  - Rendered AOI: a dashed cyan outline (`#22d3ee`, dash `[2, 2]`) with corner labels A–B–C–D (symbol layer); a picked kab/kota is outlined from the union of its kelurahan, filtered by `kabkota` in the PMTiles.

- [ ] **Step 1: Read** the current terra-draw and maplibre-adapter docs via `web-fetch`.
- [ ] **Step 2: Write the failing Playwright tests.**
  - `drawing a box updates the KPIs` (drag over the fixture polygon's centroid → flagged changes).
  - `a box over the sea shows dashes and the empty state`.
  - `picking a kabkota filters the kpis`.
  - `reset returns to all`.
- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Implement.**
- [ ] **Step 5: Run** Playwright and vitest. Expected: PASS.
- [ ] **Step 6: Commit** `feat(m3): aoi draw and kabkota/kecamatan picker`.

### Task 8: History tab

**Files:**
- Create `web/src/components/HistoryTab.tsx`.
- Modify `App.tsx`, `TabBar.tsx` (tabs `now | history | compare | method`), the i18n files.
- Test: Playwright.

**Interfaces:**
- Consumes: `loadEventIndex`, `loadEvent`; `validation.json` `status` rows; the Task 4–7 components with an `EventTimeline` in place of the live timeline.
- Produces: `<HistoryTab lang />`, with the event picker and the same map, scrubber, rail and AOI as Now. Default event = the first in the index. The scrubber starts at the event's last hour.

- [ ] **Step 1: Write the failing Playwright tests.**
  - `history lists four events`.
  - `choosing an event loads its timeline and shows its validation row` (hit rate formatted with `formatMetric`).
  - `event file 404 shows an error, not a blank map`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** The no-data and empty states are the same components as Now.
- [ ] **Step 4: Run** Playwright. Expected: PASS.
- [ ] **Step 5: Commit** `feat(m3): history tab over validation events`.

### Task 9: Compare tab

**Files:**
- Create `web/src/components/CompareTab.tsx`, `web/src/components/SwipeMap.tsx`, `web/src/compare.ts`.
- Test `web/src/compare.test.ts`, plus Playwright.

**Interfaces:**
- Consumes: `kpisAt`, `statusAt`; the live timeline and the event timelines.
- Produces:
  - `type Moment = { source: "live" | string; hour: number }`;
  - `kpiDelta(a: HourKpis, b: HourKpis): Record<keyof HourKpis, number | null>` (null when either side is null);
  - `<CompareTab lang />`, with A and B pickers (source + hour), `SwipeMap`, and the delta row.

- [ ] **Step 1: Write the failing vitest cases.**
  - `delta B-A`.
  - `delta null when a side is null`.
  - `same moment gives zeros`.
- [ ] **Step 2: Write the failing Playwright tests.**
  - `compare shows two maps and a swipe handle` (`role="slider"`, keyboard-movable).
  - `delta row reads +1 for flagged` (fixture hours 1 → 3).
- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Implement.**
  - The two MapLibre maps are synced on `move`. The B map is clipped with CSS `clip-path: inset(0 0 0 X%)`.
  - A delta is coloured warm only when flooding grew (flagged ↑, reports ↑); otherwise it stays grey. Deltas never use green.
  - The default is A = 24 h ago, B = now.
- [ ] **Step 5: Run** vitest and Playwright. Expected: PASS.
- [ ] **Step 6: Commit** `feat(m3): compare two moments with swipe map`.

### Task 10: Tablet and mobile layouts

**Files:** Modify `web/src/App.tsx`, `web/src/index.css`; create `web/src/components/{Drawer,BottomSheet,SituationCard}.tsx`. Test: Playwright projects or viewports 375 × 812, 820 × 1180, 1440 × 900.

**Interfaces:**
- **768–1279 px:**
  - the left rail is a drawer opened by a bell button with a count badge (`aria-expanded`);
  - the right rail is a collapsible bottom panel;
  - the scrubber stays.
- **< 768 px:**
  - a full-screen map;
  - at the top, a `SituationCard` (flagged count + status words + data age) and a horizontally scrollable KPI strip;
  - at the bottom, a sheet with tabs Peringatan / Area / Linimasa, with the scrubber above the sheet.

- [ ] **Step 1: Write the failing Playwright tests,** run at each of the three widths for each tab:
  - `no horizontal overflow at <width>` (`scrollWidth <= clientWidth`);
  - `disclaimer and data age visible at <width>`;
  - `bell opens the alert drawer at 820`;
  - `bottom sheet tabs at 375`;
  - `touch targets ≥ 44 px at 375` (every visible `button, [role=tab], [role=slider], select, a` has a box ≥ 44 × 44).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full Playwright suite. Expected: PASS at all three widths. Take screenshots at each width for each tab and look at every one; fix any collision before you commit.
- [ ] **Step 5: Commit** `feat(m3): tablet drawer and mobile bottom sheet`.

### Task 11: Impeccable critique and fixes

- [ ] **Step 1: Run** the `impeccable` skill's critique on the built site, from screenshots of every tab at 375, 820 and 1440 px against a local `vite preview` with the fixtures.
- [ ] **Step 2: Fix** each Critical and Important finding. Each one gets a Playwright or vitest assertion that pins it where it is testable (contrast, overflow, focus order, copy); log the visual-only ones in the ledger. Then run the full suite.
- [ ] **Step 3: Commit** `fix(m3): impeccable critique fixes`.

### Task 12: Done check

- [ ] **Step 1: Run the full suite:** `uv run pytest -q`, ruff, ruff format --check, mypy (with and without the `ml` group), sqlfluff, and in `web/` eslint, `tsc -b`, vitest, build, and Playwright at 375/820/1440. Expected: all green.
- [ ] **Step 2: Ask** before pushing to main and deploying. After approval:
  1. Push.
  2. Dispatch `ci.yml`, `deploy-web.yml` and `hourly.yml`.
  3. Check that `https://cloudbreak-atlas.pages.dev/data/timeline.json` has `hours == 168`.
  4. Check every tab at 375, 820 and 1440 px.
- [ ] **Step 3:**
  1. Mark M3 ✅ in PRD §12 with the date.
  2. Update the README (dashboard section, screenshots path).
  3. Commit `docs(m3): mark milestone done`.

## Self-review notes
- **Spec coverage:**

  | PRD item | Task |
  |---|---|
  | §10.1 stack | 4, 5, 7 |
  | §10.2 tabs | 4, 8, 9 |
  | §10.3 left rail | 4, 6 |
  | §10.3 centre | 4, 6, 7 |
  | §10.3 right rail | 5 |
  | §10.3 scrubber | 4 |
  | §10.3 interaction | 6 |
  | §10.4 | 10 |
  | §10.5 | Global Constraints, 5, 11 |
  | §12 done-when | 10, 11 |
  | §3 "is it getting worse" | 4, 9 |

- **Deliberate limits** (also logged in §15 by Task 0):
  - satellite extent polygons only at the latest hour;
  - BMKG warnings only at the latest hour;
  - gauges not filtered by AOI (they are upstream signals).
