# M0 Feasibility Spike Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prove, with live calls and measurements, which PRD §7 data sources work over Jabodetabek. Record the verified endpoint, latency, licence and fixture for each one, and measure the real Sentinel-1 revisit.

**Architecture:**
- Small probe functions in `src/floodlens/feasibility.py` (pure helpers, unit-tested) and `src/floodlens/probes.py` (network calls).
- Live tests in `tests/live/` assert that each endpoint still returns the fields we rely on.
- A notebook `notebooks/m0_feasibility.ipynb` calls the probes and records the measurements.
- Findings go into `docs/m0/sources.md` and then PRD §7.

**Tech Stack:**
- **Runtime:** Python 3.12 via uv; httpx, pyyaml.
- **Dev:** pytest, ruff, mypy.
- **uv group `m0`:** pystac-client, planetary-computer, rioxarray, geopandas, jupyter, nbconvert. Docker images `ghcr.io/osgeo/gdal:ubuntu-small-latest` and `protomaps/go-pmtiles`.

**Spec:** [PRD.md](../../../PRD.md) §7 (sources), §12 M0 row. Conventions: [CLAUDE.md](../../../CLAUDE.md).

## Global Constraints
- **AOI bbox (lon/lat):** `106.30, -6.90, 107.30, -5.90`.
- **Kab/kota codes:** `31.71 31.72 31.73 31.74 31.75 32.01 32.16 32.71 32.75 32.76 36.03 36.71 36.74`. 31.01 Kepulauan Seribu is excluded.
- **adm4 code format:** `NN.NN.NN.NNNN`.
- **M0 done when (PRD §12):** a notebook is committed, and PRD §7 is updated with verified endpoints, latency and licences.
- **Fixtures:** trimmed to ≤ 5 features or ≤ 200×200 px; no file in git over 5 MB. **Crowd-report fixtures keep no text, image or username fields.**
- **Downloads** go to `data/` (git-ignored). Never full Sentinel-1 scenes.
- **Commits:** after each task, with `uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest` green first.
- **Stop and ask the user** before:
  - using any credential (GSMaP FTP, GFM, R2);
  - any licence decision;
  - any finding that would change PRD.md beyond filling §7 with verified values (for example dropping or switching a source).

## Review Focus
1. **An endpoint that answers 200 but with a changed schema.** The live tests assert the fields themselves, not just the status code.
2. **Personal data leaking into committed fixtures** (PetaBencana `text`, `image_url`, usernames). `strip_personal` is tested, and a test scans every fixture.
3. **Timezones in latency figures.** BMKG `+07:00` against STAC UTC. Helpers take aware datetimes only, and tests pin the UTC result.
4. **Revisit statistics biased by partial-AOI scenes.** Only acquisitions covering ≥ 80 % of the AOI count, and a test pins that rule.
5. **Raw adm4 codes in other formats** (`3171011001`, `31.71.01.1001`, int). `normalize_adm4` handles all of them, and tests pin it.

---

### Task 1: Scaffold, .gitignore, source config

**Files:** create `.gitignore`, `pyproject.toml`, `config/sources.yaml`, `src/floodlens/__init__.py`, `src/floodlens/config.py`, `tests/test_config.py`

**Interfaces:**
- Produces: `load_sources(path: Path = Path("config/sources.yaml")) -> dict[str, dict[str, Any]]`. Every source has the keys `url`, `licence`, `access`, `latency`, `status`, and `status` ∈ {`unverified`, `verified`, `fallback`, `blocked`}. Missing keys raise `ValueError` naming the source.

- [ ] Write `.gitignore`. It covers:
  - `.env`, `data/`, `dist/`;
  - `.venv/`, `__pycache__/`, `.mypy_cache/`, `.ruff_cache/`, `.pytest_cache/`, `.ipynb_checkpoints/`;
  - `*.tif`, `*.pmtiles`, `*.duckdb`;
  - `.claude/settings.local.json`, `.impeccable/config.local.json`.
- [ ] Write `pyproject.toml`:
  - project `floodlens` (Python `>=3.12,<3.13`, src layout, deps httpx and pyyaml);
  - dev group with pytest, ruff, mypy, types-PyYAML; group `m0` as in Tech Stack;
  - ruff line length 100, rules `E,F,I,UP,B`; mypy strict on `src`;
  - pytest marker `live`, with `addopts = "-m 'not live'"`.
- [ ] Write `config/sources.yaml` with the AOI, the kab/kota codes and one entry per PRD §7 source, all `status: unverified`.
- [ ] Failing tests:
  - `test_all_sources_have_required_keys`: the real config loads, and it contains at least `petabencana_reports`, `petabencana_gauges`, `bmkg_forecast`, `bmkg_cap`, `gsmap`, `gfm`, `s1_rtc`, `boundaries`;
  - `test_missing_key_names_source`: a tmp YAML missing `licence` raises `ValueError` whose message contains the source id.
- [ ] Implement `load_sources`, run the checks, commit `chore: scaffold package, gitignore and source config`.

### Task 2: Pure feasibility helpers

**Files:** create `src/floodlens/feasibility.py`, `tests/test_feasibility.py`

**Interfaces:**
- Produces:
  - `normalize_adm4(raw: str | int) -> str`: `3171011001`, `"31.71.01.1001"` and `" 3171011001 "` all give `"31.71.01.1001"`; anything that is not 10 digits raises `ValueError`.
  - `strip_personal(feature: dict) -> dict`: returns a copy whose `properties` keep only `pkey, created_at, disaster_type, report_data, tags, url` (reports) and drop `text`, `image_url`, `title`, `partner_*`, and anything with `user` in the key.
  - `revisit_stats(acquired: list[datetime], coverage: list[float], min_coverage: float = 0.8) -> dict[str, float | int]` with keys `n`, `median_gap_days`, `max_gap_days`. It counts only scenes with coverage ≥ `min_coverage`, collapses same-day scenes into one date, and requires aware datetimes (naive raises `ValueError`).
  - `latency_hours(observed: datetime, available: datetime) -> float`: aware only.
  - `aoi_coverage(bbox: tuple[float, float, float, float], aoi: tuple[float, float, float, float]) -> float`: the fraction of the AOI area inside `bbox`.

- [ ] Failing tests, one per Review Focus line 2–5:
  - `test_normalize_adm4_variants`;
  - `test_normalize_adm4_rejects_short`;
  - `test_strip_personal_drops_text_image_user`;
  - `test_revisit_ignores_partial_scenes`: 3 scenes at 100 %, 100 %, 30 % coverage on days 1, 4 and 6 give `n == 2`, median 3.0;
  - `test_revisit_same_day_collapses`;
  - `test_latency_mixed_tz`: `2026-01-23T12:00+07:00` → `2026-01-23T08:00Z` = 3.0;
  - `test_naive_datetime_rejected`;
  - `test_aoi_coverage_half`: the bbox covers the western half of the AOI → 0.5.
- [ ] Implement, run the checks, commit `feat(m0): feasibility helpers`.

### Task 3: Credential-free live probes (PetaBencana, BMKG, BPBD)

**Files:** create `src/floodlens/probes.py`, `tests/live/test_sources_live.py`, `tests/test_fixtures_clean.py`, `tests/fixtures/{petabencana,bmkg,bpbd}/…`

**Interfaces:**
- Produces, in `probes.py` (httpx, timeout 30 s; each returns the parsed payload and raises on HTTP error):
  - `fetch_petabencana_reports(admin: str, seconds: int = 604800) -> dict`;
  - `fetch_petabencana_gauges(admin: str = "ID-JK") -> dict`;
  - `fetch_bmkg_forecast(adm4: str) -> dict`;
  - `fetch_bmkg_cap_index() -> str`;
  - `fetch_bpbd_waterlevel() -> str`.

- [ ] Write the live tests first (`@pytest.mark.live`):
  - reports: a GeoJSON FeatureCollection whose features have `pkey` and `created_at`;
  - gauges: features carry a level and a warning-level field;
  - BMKG forecast for `31.71.01.1001`: non-empty forecast entries with a time and a weather field;
  - CAP index: parses as XML/RSS;
  - BPBD: HTML containing "Katulampa".

  Run `uv run pytest -m live tests/live -v`. Expected: FAIL (no module).
- [ ] Implement `probes.py`. Run the live tests and adjust URLs and field names to what the sources actually return (search their docs). Record each verified URL in `config/sources.yaml` (`status: verified`).
- [ ] Save fixtures with `strip_personal` applied: `petabencana/reports.json`, `petabencana/gauges.json`, `bmkg/forecast_3171011001.json`, `bmkg/cap_index.xml` (plus one CAP alert if any is active), `bpbd/waterlevel.html`.
- [ ] Write the test `test_no_personal_fields_in_fixtures`: walk `tests/fixtures/**.json`; no key named `text`, `image_url`, `username` or `user*` has a non-null value. Run it.
- [ ] Write `docs/m0/sources.md` sections for these sources: endpoint, auth, observed update cadence, quoted licence (or "terms not found" → **ask the user** for BPBD), and the fixture filename.
- [ ] Run the checks, commit `feat(m0): live probes and fixtures for petabencana, bmkg, bpbd`.

### Task 4: Sentinel-1 revisit and access

**Files:** modify `src/floodlens/probes.py`, `tests/live/test_sources_live.py`, `docs/m0/sources.md`

**Interfaces:**
- Produces: `search_s1_rtc(aoi: tuple[float, float, float, float], start: str, end: str) -> list[dict]`, one dict per item: `id, datetime (aware), relative_orbit, orbit_state, platform, bbox, created (aware | None)`.

- [ ] Live test `test_s1_rtc_search_returns_items`: searching the AOI over 2026-11-01/2026-11-30 returns ≥ 1 item with all keys. Watch it FAIL, implement it with pystac-client against the Planetary Computer STAC, and watch it PASS.
- [ ] In the notebook (Task 7) run the search for `2026-06-24/now`. Then compute `revisit_stats` overall and per orbit direction (coverage via `aoi_coverage`), plus median `latency_hours(datetime, created)` where `created` exists.
- [ ] Read one VV asset over the AOI at about 20 m (overview level or `out_shape` decimation) with rioxarray. Record the peak process RSS (`psutil`) and the elapsed time. Go criterion: < 2 GB RSS.
- [ ] If the Planetary Computer fails or lacks 2026 S1C/D items, query CDSE STAC (`https://stac.dataspace.copernicus.eu/v1`, anonymous search) instead and record it.
- [ ] Write the results into `docs/m0/sources.md`, run the checks, commit `feat(m0): sentinel-1 revisit probe`.

### Task 5: Boundaries, BMKG join key, tiling tools

**Files:** modify `src/floodlens/probes.py`, `docs/m0/sources.md`, `config/sources.yaml`

- [ ] Find an adm4 boundary dataset for Indonesia: HDX COD-AB first, then geoBoundaries, then BIG. Download to `data/raw/boundaries/`. Filter to the 13 kab/kota codes using `normalize_adm4` on the code field. Record the dataset, vintage, licence (quoted), field names and feature count (expected 1,400–1,600). If the only adm4 source needs a licence decision or registration, **stop and ask**.
- [ ] Join-key check: call `fetch_bmkg_forecast` for 5 random filtered codes. Record how many return data.
- [ ] Check GDAL PMTiles output: write 50 filtered polygons to `data/probe.geojson`, run `docker run --rm -v "<abs data path>:/data" ghcr.io/osgeo/gdal:ubuntu-small-latest ogr2ogr -f PMTiles /data/probe.pmtiles /data/probe.geojson -dsco MINZOOM=7 -dsco MAXZOOM=13`, and record success and size.
- [ ] Check the basemap: run `docker run --rm -v "<abs data path>:/data" protomaps/go-pmtiles extract https://build.protomaps.com/<latest>.pmtiles /data/basemap.pmtiles --bbox=106.30,-6.90,107.30,-5.90 --maxzoom=15` and record its size. Look up the current EOX s2cloudless WMTS template and licence.
- [ ] Update `config/sources.yaml` and `docs/m0/sources.md`, run the checks, commit `feat(m0): boundaries, join key and tiling checks`.

### Task 6: Credential-gated sources (GSMaP, GFM, R2)

- [ ] **Stop and ask the user** for: JAXA GSMaP NRT FTP credentials, GFM account credentials, and R2 account id and keys. They go in `.env`, never in chat logs or git. Mark these sources `status: blocked` until they are provided.
- [ ] Once the credentials are provided:
  - **GSMaP:** live test that lists the hourly directory and downloads the newest file. Record the path pattern, grid and latency (file time vs listing time). Fixture: AOI crop as `.npy`.
  - **GFM:** live test that authenticates and lists AOI products for the last 30 days. Record the endpoints, layer names, pixel coding and latency. Fixture: 200×200 crop.
  - **R2:** DuckDB `COPY … TO 'r2://…'`, then read it back. Record which URL scheme works.
- [ ] Run the checks, commit `feat(m0): gsmap, gfm and r2 probes`.

### Task 7: Notebook and PRD §7 sign-off

**Files:** create `notebooks/m0_feasibility.ipynb`; modify `PRD.md` §7, §14 and §15

- [ ] Build the notebook. Its cells: one per source, calling the `probes.py` functions and printing the key numbers; the S1 revisit table and a gap histogram; the boundary count; a summary table. Run it with `uv run --group m0 jupyter nbconvert --to notebook --execute --inplace notebooks/m0_feasibility.ipynb`, so the outputs are committed.
- [ ] Update PRD §7. Each row gets the verified endpoint, measured latency, quoted licence and ✅ / ⚠ status. Move the answered §14 questions into §15. **If any source must be dropped or switched, stop and ask before editing.**
- [ ] Done check: the notebook executes without error, and §7 has no unverified row (blocked rows only if the user chose to defer them). Run the checks, commit `docs(m0): feasibility notebook and verified source table`, and report to the user.
