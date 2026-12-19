# M2 — Own SAR Method + Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build our own Sentinel-1 flood masks (Otsu change detection and a Sen1Floods11 U-Net), choose the v1 SAR mask against GFM by the two-stage validation, backfill the four validation events, publish the validation report and a Method tab, and run it all from an Airflow docker-compose stack.

**Architecture:** Every step is a `python -m floodlens <task>` command; Airflow DAGs and GitHub workflows only call it. SAR inputs are AOI windows read from Planetary Computer RTC COGs onto one fixed 20 m UTM grid, next to a static mask stack (HAND, permanent water, built-up, cropland) on the same grid. Each event is replayed into its own lake root (`data/events/<id>`) with the existing ingest → dbt → gold path, run hour by hour with `run_ts`; validation reads those lakes and writes `docs/validation/`.

**Tech Stack:** Python 3.12 / uv, numpy, rasterio, geopandas, DuckDB, dbt-duckdb; new uv groups `sar` (pystac-client, planetary-computer, pysheds) and `ml` (torch CUDA, segmentation-models-pytorch); Airflow 3 + Postgres in docker-compose; React/Vite for the Method tab.

**Spec:** [PRD.md](../../../PRD.md) §9.1, §9.4, §11, §12 (M2), decision log rows of 2026-12-19 (two-stage selection, fixed passes, VV/VH U-Net).

## Global Constraints
- One CLI, `python -m floodlens <task>`; no logic in DAG files or workflow YAML.
- Method thresholds live in `config/method/v1.yaml`, each with a `reason`; never hard-coded.
- Validate every external response with pandera at ingest; a failed check quarantines the partition.
- 16 GB RAM, Docker/WSL2 capped at 8 GB, RTX 3060 6 GB, **100 GB disk**; never download full Sentinel-1 scenes, read AOI windows from COGs; SAR stored as int16 dB COGs at 20 m.
- No data file over 5 MB in git; no personal data from crowd reports in fixtures or outputs (only location, time, depth, link).
- AOI bbox `[106.30, -6.90, 107.30, -5.90]` (`config/sources.yaml` `aoi_bbox`); grid EPSG:32748, 20 m.
- Urban (WorldCover built-up) pixels are "not assessed / low detectability" for every SAR method.
- Our status vocabulary only; never official SIAGA labels.
- Gold marts carry `method_version`; the new method is `v1`.
- i18n through `web/src/i18n/{id,en}.json`, Bahasa Indonesia default; tabular numerals; the always-visible disclaimer stays.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; author `69756658+egaortega13@users.noreply.github.com`.
- Context7 needs `/mcp` auth here: read current Airflow 3 / pysheds / segmentation-models-pytorch docs through the `web-fetch` agent before writing code against them.

## Event table (from PRD §9.4)

| id | status window (UTC) | passes (UTC) | track |
|---|---|---|---|
| `2020-01` | 2019-12-30T17:00 → 2020-01-03T17:00 | 2020-01-02T11:15 | asc 98 |
| `2021-02` | 2021-02-18T17:00 → 2021-02-22T17:00 | 2021-02-21T22:33 | desc 47 |
| `2025-03` | 2025-03-02T17:00 → 2025-03-05T17:00 | 2025-03-03T22:25 | desc 149 |
| `2026-01` | 2026-01-16T17:00 → 2026-01-31T17:00 | 2026-01-18T11:15, 2026-01-30T11:15 | asc 98 |

Reference image per pass: median of the same track's acquisitions 1 Jul – 30 Sep of the previous calendar year (at most `reference_max_scenes` scenes).

## Review Focus
1. **A pass that covers only part of the AOI (2025, track 149):** kelurahan the pass did not observe, or observed below `observed_share_min`, must be *unscored*, never counted as dry. Test: `test_unobserved_kelurahan_unscored` (Task 9).
2. **NaN / nodata at frame seams and swath edges:** must be invalid, never dry or flooded. Tests: `test_nan_pixels_invalid` (Task 4), `test_predict_nan_input` (Task 6).
3. **A dry scene with no bimodal tile:** change detection returns no flood, not a threshold fitted to noise. Test: `test_no_bimodal_tile_no_flood` (Task 4).
4. **Replay leakage:** reports or rain stamped after `run_ts` must not affect status at `run_ts` when a whole event window sits in bronze at once. Test: `test_replay_ignores_future_rows` (Task 12).
5. **Truth tables carry personal data:** truth CSVs and validation JSON hold only kelurahan codes, times and counts. Test: `test_truth_has_no_personal_fields` (Task 10).

---

### Task 1: Method v1, event config and dependency groups

**Files:**
- Create: `config/method/v1.yaml`, `config/validation_events.yaml`, `src/floodlens/events.py`, `tests/test_events.py`
- Modify: `pyproject.toml` (groups `sar`, `ml`; torch CUDA index), `config/sources.yaml` (add `sen1floods11`, status `untested`)

**Interfaces:**
- Produces: `Event(id: str, name: str, window_start: datetime, window_end: datetime, passes: list[PassRef])`, `PassRef(time: datetime, orbit_state: str, relative_orbit: int)`, `load_events(path=Path("config/validation_events.yaml")) -> dict[str, Event]`, `reference_season(p: PassRef) -> tuple[date, date]` (1 Jul – 30 Sep of `p.time.year - 1`). `load_settings(method_version="v1")` returns v0 keys plus the v1 keys below.

- [ ] **Step 1: Write the failing tests**
```python
def test_events_match_prd():
    ev = load_events()
    assert list(ev) == ["2020-01", "2021-02", "2025-03", "2026-01"]
    assert [p.relative_orbit for p in ev["2026-01"].passes] == [98, 98]
    for e in ev.values():
        assert all(e.window_start <= p.time <= e.window_end for p in e.passes)


def test_reference_season_previous_dry_season():
    p = load_events()["2020-01"].passes[0]
    assert reference_season(p) == (date(2019, 7, 1), date(2019, 9, 30))


def test_v1_extends_v0_with_reasons():
    raw = yaml.safe_load(Path("config/method/v1.yaml").read_text())
    assert all("reason" in v for v in raw.values())
    s = load_settings(method_version="v1")
    assert s.method["rain_3h_watch_mm"] == 30 and s.method["hand_max_m"] == 15
```
- [ ] **Step 2: Run** `uv run pytest tests/test_events.py -v` — Expected: FAIL (`floodlens.events` missing).
- [ ] **Step 3: Write `config/method/v1.yaml`** — every v0 key unchanged, plus (value / reason):
  - `sar_mask: gfm` (placeholder until Task 11 picks; reason says so)
  - `hand_max_m: 15` (PRD §9.1; flood water sits near drainage)
  - `hand_stream_cells: 1000` (stream start at ~0.9 km² upstream area on 30 m FABDEM)
  - `perm_water_occurrence_min: 80` (JRC occurrence %; water ≥ 80 % of months 1984–2021 is permanent)
  - `otsu_tile_px: 256` (5.1 km tiles at 20 m, enough pixels for a histogram)
  - `otsu_ashman_d_min: 2.0` (Ashman D > 2 = clearly bimodal, Chini et al. 2017)
  - `otsu_min_class_share: 0.1` (a tile with < 10 % in one class is not usable for a split)
  - `water_db_max: -15.0` (VV backscatter of open water is below ~-15 dB; also the single-image fallback)
  - `reference_max_scenes: 6`
  - `unet_threshold: 0.5`
  - `open_built_share_max: 0.5` (kelurahan with < 50 % built-up are "open" for SAR scoring)
  - `observed_share_min: 0.5` (a kelurahan counts as observed when the pass saw ≥ 50 % of its non-built area)
  - `sar_flag_fraction: 0.05`, `sar_flag_min_m2: 10000` (same as the GFM flag thresholds in v0)
- [ ] **Step 4: Write `config/validation_events.yaml`** from the event table above, each event with `name`, `window_start`, `window_end`, `passes`, and a `truth` list (`petabencana_reports`, plus `petabencana_floods` for `2020-01`, plus `news_csv` where Task 10 adds one). Implement `events.py`.
- [ ] **Step 5: Dependency groups** — `sar = ["pystac-client", "planetary-computer", "pysheds"]`; `ml = ["torch", "segmentation-models-pytorch"]` with torch from the CUDA 12.x PyTorch index (`[tool.uv.sources]` + `[[tool.uv.index]]`, `explicit = true`). Run `uv sync --group sar --group ml` and `uv run --group ml python -c "import torch; print(torch.cuda.is_available())"` — Expected: `True`. Record the installed disk size in the ledger.
- [ ] **Step 6: Run** `uv run pytest -q && uv run ruff check . && uv run mypy` — Expected: all pass.
- [ ] **Step 7: Commit** `feat(m2): method v1, validation events and sar/ml groups` (include the PRD.md changes and this plan).

### Task 2: Static SAR mask stack

**Files:**
- Create: `src/floodlens/process/sar_masks.py`, `tests/test_sar_masks.py`
- Modify: `src/floodlens/__main__.py` (task `build-sar-masks`), `tests/test_cli.py`

**Interfaces:**
- Consumes: `load_aoi()`, `WORLDCOVER` URLs from `process/vuln_inputs.py`, `config/sources.yaml` `fabdem` / `jrc_gsw`.
- Produces: `Grid(transform: Affine, width: int, height: int, crs: str = "EPSG:32748")`; `sar_grid(aoi=load_aoi(), res=20.0) -> Grid` (bounds snapped outward to 20 m); `hand(dem: np.ndarray, transform: Affine, stream_cells: int) -> np.ndarray` (float32 m, NaN where DEM is nodata); `MASK_BANDS = ("hand_ok", "perm_water", "built", "cropland")`; `build_sar_masks(settings) -> Path` writing `{lake_root}/static/sar_masks.tif` (uint8, 4 bands in that order, on `sar_grid()`); `load_masks(settings) -> dict[str, np.ndarray]` (bool arrays).

- [ ] **Step 1: Failing tests**
  - `test_sar_grid_snapped`: `sar_grid()` has `transform.a == 20`, `transform.c % 20 == 0`, `transform.f % 20 == 0`, width and height within 5,500–5,700.
  - `test_hand_valley`: a synthetic 50×50 V-shaped DEM (channel row 25 at 0 m, rising 1 m per cell to each side, sloping 0.01 m per cell along the channel) gives `hand[25, :] == 0` and `hand[20, 10] == pytest.approx(5, abs=0.5)`.
  - `test_hand_nodata_nan`: DEM nodata cells give NaN.
  - `test_build_sar_masks_bands` on tiny synthetic GeoTIFFs (DEM, JRC, WorldCover) written to `tmp_path` and passed by path: output has 4 uint8 bands; a JRC 95 % cell is `perm_water`; WorldCover 50 is `built`, 40 is `cropland`.
- [ ] **Step 2: Run** `uv run --group sar pytest tests/test_sar_masks.py -v` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `hand` with pysheds (fill pits → fill depressions → resolve flats → D8 flow direction → accumulation → streams where accumulation ≥ `stream_cells` → `compute_hand`); `build_sar_masks` downloads the FABDEM zip once to `data/raw/fabdem/` (keep only the AOI tiles, delete the zip after extraction), computes HAND on the native 30 m mosaic, then reprojects HAND (bilinear), JRC occurrence (nearest) and WorldCover (mode) onto `sar_grid()`. `build_sar_masks` accepts optional source paths for the test. CLI task `build-sar-masks`.
- [ ] **Step 4: Run** tests — Expected: PASS. Then live: `uv run --group sar python -m floodlens build-sar-masks` — Expected: a ~30 MB file; print the share of pixels per band (built ≈ 35–55 % of the AOI, perm_water < 10 %). Record shares and runtime in the ledger.
- [ ] **Step 5: Commit** `feat(m2): sar mask stack (hand, permanent water, built-up, cropland)`.

### Task 3: Sentinel-1 pass reader

**Files:**
- Create: `src/floodlens/process/sar.py`, `tests/test_sar.py`, `tests/fixtures/sar/` (two tiny synthetic COG "frames", < 100 KB)

**Interfaces:**
- Consumes: `probes.search_s1_rtc`, `Grid`, `sar_grid`, `PassRef`, `reference_season`.
- Produces: `Scene(time: datetime, orbit_state: str, relative_orbit: int, hrefs: dict[str, list[str]])` (one per pass date, frames grouped); `find_scenes(aoi, start, end, relative_orbit: int | None = None) -> list[Scene]`; `read_db(hrefs: list[str], grid: Grid, sign: Callable[[str], str] = planetary_computer.sign) -> np.ndarray` (float32 dB, `10*log10(linear)`, NaN where no frame or linear ≤ 0; frames mosaicked first-valid); `scene_for(p: PassRef) -> Scene` (± 30 min match, raises `LookupError` naming the pass); `reference_db(p: PassRef, grid, max_scenes) -> np.ndarray` (nan-median); `cache_db(arr, path)` / `load_db(path)` (int16 = round(dB×100), nodata −32768, COG deflate).

- [ ] **Step 1: Failing tests**
  - `test_read_db_mosaics_frames`: two overlapping fixture frames, identity `sign`, a small `Grid` → no NaN in the overlap, the first frame's value wins, NaN outside both.
  - `test_read_db_zero_is_nan`: linear 0 → NaN.
  - `test_cache_roundtrip`: dB −17.234 → −17.23; NaN stays NaN.
  - `test_scene_for_missing_raises`.
- [ ] **Step 2: Run** `uv run --group sar pytest tests/test_sar.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** with `rasterio.vrt.WarpedVRT` (bilinear, `dst_crs`, `dst_transform`, `dst_width`, `dst_height` from the grid); VH read the same way when asked (`band="vv"|"vh"`, `res` parameter so Task 9 can read at 10 m).
- [ ] **Step 4: Run** tests — Expected: PASS. Live check: `scene_for` finds all five passes of the event table; record frame counts.
- [ ] **Step 5: Commit** `feat(m2): sentinel-1 pass reader on the 20 m grid`.

### Task 4: Otsu change detection

**Files:**
- Create: `src/floodlens/process/otsu.py`, `tests/test_otsu.py`

**Interfaces:**
- Consumes: mask dict from `load_masks`, method v1 values.
- Produces: `otsu_threshold(values: np.ndarray, bins: int = 256) -> float`; `ashman_d(values, t) -> float`; `tile_threshold(img: np.ndarray, tile_px: int, d_min: float, min_share: float) -> float | None` (median of the bimodal tiles' thresholds; `None` if no tile qualifies); `MaskResult(flood: np.ndarray, valid: np.ndarray, cropland_flag: np.ndarray)`; `change_mask(new_db, ref_db, masks, cfg) -> MaskResult`; `single_mask(vv_db, cfg) -> np.ndarray` (Stage 1: `tile_threshold` on VV with one tile = whole image, fallback `water_db_max`).

- [ ] **Step 1: Failing tests**
  - `test_otsu_bimodal`: mixture of N(−20, 1) and N(−8, 1) → threshold in (−16, −12).
  - `test_no_bimodal_tile_no_flood`: `new_db == ref_db + noise(0.3 dB)` everywhere → `flood.sum() == 0`.
  - `test_nan_pixels_invalid`: NaN in `new_db` → `valid` False there and `flood` False.
  - `test_masks_applied`: built pixels and perm_water pixels are invalid; pixels with `hand_ok` False are not flood; cropland flood pixels set `cropland_flag`.
  - `test_change_mask_detects_drop`: a 60×60 block dropping by 10 dB to −20 dB on a 512×512 scene → ≥ 95 % of that block flood, < 1 % flood elsewhere.
- [ ] **Step 2: Run** `uv run pytest tests/test_otsu.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.** Log-ratio in dB = `new_db − ref_db`; flood = `lr < t_lr` and `new_db < water_db_max` (only drops into water-like backscatter); `valid` = both finite & not built & not perm_water; flood requires `hand_ok`.
- [ ] **Step 4: Run** tests — Expected: PASS.
- [ ] **Step 5: Commit** `feat(m2): tile-based otsu change detection`.

### Task 5: Sen1Floods11 data and pixel metrics

**Files:**
- Create: `src/floodlens/ml/__init__.py`, `src/floodlens/ml/sen1floods11.py`, `src/floodlens/validate/__init__.py`, `src/floodlens/validate/metrics.py`, `tests/test_metrics.py`, `tests/test_sen1floods11.py`, `tests/fixtures/sen1floods11/` (one 32×32 cropped chip pair + a 2-line split CSV)
- Modify: `__main__.py` (task `fetch-sen1floods11`), `config/sources.yaml` (`sen1floods11` → `verified` after the live step)

**Interfaces:**
- Produces: `Counts(tp: int, fp: int, fn: int, tn: int)`; `confusion(pred: np.ndarray, truth: np.ndarray, valid: np.ndarray) -> Counts`; `precision`, `recall`, `f1`, `csi`, `false_alarm_rate` (each `(Counts) -> float | None`, `None` when the denominator is 0); `ROOT = Path("data/raw/sen1floods11")`; `fetch(dest=ROOT) -> int` (files written); `split_ids(split: Literal["train","valid","test"], root=ROOT) -> list[str]`; `load_chip(chip_id, root=ROOT) -> tuple[np.ndarray, np.ndarray]` (x float32 `[2,H,W]` VV,VH dB with NaN for nodata; y int8 `[H,W]` in {−1 nodata, 0 dry, 1 water}).

- [ ] **Step 1: Failing tests**
  - `test_confusion_ignores_invalid` and `test_metrics_none_on_empty` (e.g. `csi(Counts(0,0,0,5)) is None`).
  - `test_f1_csi_values`: `Counts(8,2,2,88)` → precision 0.8, recall 0.8, f1 0.8, csi 8/12.
  - `test_load_chip_fixture`: shapes `(2,32,32)` and `(32,32)`; label values ⊆ {−1,0,1}.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.** `fetch` lists objects via the anonymous GCS JSON API (`https://storage.googleapis.com/storage/v1/b/sen1floods11/o?prefix=v1.1/data/flood_events/HandLabeled/{S1Hand,LabelHand}/` and `v1.1/splits/flood_handlabeled/`), downloads into `dest` (each file into the dataset directory only; skip existing). Read the split CSV format from the downloaded files before writing `split_ids`.
- [ ] **Step 4: Run** tests — Expected: PASS. Live: `uv run python -m floodlens fetch-sen1floods11` — Expected: 446 S1Hand + 446 LabelHand files, ≈ 1 GB; split sizes recorded (≈ 252 / 89 / 90).
- [ ] **Step 5: Commit** `feat(m2): sen1floods11 loader and pixel metrics`.

### Task 6: U-Net training and tiled inference

**Files:**
- Create: `src/floodlens/ml/unet.py`, `tests/test_unet.py` (skipped unless torch is importable: `pytest.importorskip("torch")`)
- Modify: `__main__.py` (task `train-unet`), `.gitignore` (`models/`)

**Interfaces:**
- Consumes: `split_ids`, `load_chip`, `confusion`, `csi`.
- Produces: `NORM: tuple[tuple[float,float], tuple[float,float]]` (VV/VH dB mean, std from the train split, written into the checkpoint); `build_model() -> torch.nn.Module` (`smp.Unet("resnet34", encoder_weights="imagenet", in_channels=2, classes=1)`); `train(root, out=Path("models/unet_s1f11.pt"), epochs=60, batch=8, lr=1e-3, seed=42) -> dict[str, float]` (best valid CSI); `load_model(path) -> tuple[Module, NORM]`; `predict(model, norm, x_db: np.ndarray, tile=512, overlap=64, device=None) -> np.ndarray` (float32 probability `[H,W]`, NaN where any input band is NaN).

- [ ] **Step 1: Failing tests** (CPU, `encoder_weights=None` through a test-only argument)
  - `test_predict_shape_odd_size`: input `[2, 700, 530]` → output `(700, 530)`, values in [0,1].
  - `test_predict_nan_input`: NaN pixels → NaN output; finite elsewhere.
  - `test_train_one_step_reduces_loss`: two fixture chips, 3 steps, loss decreases.
- [ ] **Step 2: Run** `uv run --group ml pytest tests/test_unet.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.** Loss = BCE + Dice on labelled pixels only (−1 masked); NaN inputs filled with the band mean after normalising; random flips/rot90; AdamW, cosine LR, AMP fp16; keep the checkpoint with the best valid CSI; `predict` with Hann-weighted overlap blending.
- [ ] **Step 4: Run** tests — Expected: PASS. Train: `uv run --group ml python -m floodlens train-unet` — Expected: finishes on the RTX 3060 within ~1 h, peak VRAM < 6 GB; best valid CSI recorded in the ledger (published S1-only baselines are ≈ 0.5–0.7 IoU; below 0.4 is a finding to debug before Task 7).
- [ ] **Step 5: Commit** `feat(m2): sen1floods11 u-net training and tiled inference` (code only; the checkpoint stays out of git).

### Task 7: SAR Stage 1 — Sen1Floods11 test split

**Files:**
- Create: `src/floodlens/validate/stage1.py`, `tests/test_stage1.py`, output `docs/validation/sar_stage1_sen1floods11.csv`
- Modify: `__main__.py` (task `validate-stage1`)

**Interfaces:**
- Consumes: `single_mask`, `load_model`, `predict`, `confusion`, metric functions, `split_ids("test")`.
- Produces: `stage1(root, model_path) -> pd.DataFrame` with columns `method` (`otsu`, `unet`), `tp, fp, fn, tn, precision, recall, f1, csi` (pooled over all test pixels); CSV at the path above.

- [ ] **Step 1: Failing test** `test_stage1_pooled_counts`: two fixture chips and a stub predictor that returns the label → `unet` row has `fp == fn == 0`, `csi == 1.0`; counts equal the sum over chips.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** (`stage1` takes an optional predictor callable for the test).
- [ ] **Step 4: Run** tests — Expected: PASS. Live: `uv run --group ml python -m floodlens validate-stage1` — Expected: CSV with 2 rows; numbers into the ledger.
- [ ] **Step 5: Commit** `feat(m2): sar stage 1 on the sen1floods11 test split`.

### Task 8: GFM for the event passes

**Files:**
- Modify: `src/floodlens/ingest/gfm.py` (extract `masks_for_range(start, end) -> list[tuple[datetime, list[Tile]]]` from `ingest`, reused by `ingest` unchanged in behaviour), `tests/test_ingest_gfm.py`

**Interfaces:**
- Produces: `masks_for_range(start: pd.Timestamp, end: pd.Timestamp) -> list[tuple[pd.Timestamp, list[Tile]]]`; `to_grid(tiles: list[Tile], grid: Grid) -> MaskResult` (flood/valid reprojected nearest onto the 20 m grid; `cropland_flag` all False).

- [ ] **Step 1: Live probe first**: `masks_for_range` over each pass ± 2 h. Expected: one product per pass. If the GFM archive returns nothing for a pass, write `Ruling:` (GFM unscored for that pass) and continue.
- [ ] **Step 2: Failing test** `test_to_grid_reprojects_fixture`: the existing `product_crop.zip` fixture → `MaskResult` on a small grid, flood count > 0, NaN-free bool arrays; `test_ingest_unchanged` (existing ingest tests stay green).
- [ ] **Step 3: Implement**; run `uv run pytest tests/test_ingest_gfm.py -v` — Expected: PASS.
- [ ] **Step 4: Commit** `feat(m2): gfm masks for historical passes`.

### Task 9: Event SAR runs → kelurahan fractions

**Files:**
- Create: `src/floodlens/process/sar_event.py`, `tests/test_sar_event.py`
- Modify: `src/floodlens/schemas.py` (`SarKelurahanSchema`), `__main__.py` (task `sar-event <event_id>`)

**Interfaces:**
- Consumes: `load_events`, `scene_for`, `read_db`, `reference_db`, `cache_db/load_db`, `change_mask`, `load_model`, `predict`, `masks_for_range`, `to_grid`, `gfm.kelurahan_fractions`, `read_static_gdf`, `append_bronze`.
- Produces: bronze table `sar_kelurahan` in `data/events/<id>` with columns `pass_time` (UTC), `method` (`otsu`|`unet`|`gfm`), `kelurahan_code`, `observed_m2`, `flooded_m2`, `cropland_flooded_m2`, `open_m2` (non-built area), `observed_share` (= observed_m2 / open_m2), `flood_fraction`; COGs `data/events/<id>/sar/<pass>_<method>.tif` (uint8: 0 dry, 1 flood, 255 invalid). `run_sar_event(event_id: str, settings) -> int` (rows written). A method whose input is missing (no checkpoint, no GFM product) is skipped with a log line, never fabricated.

- [ ] **Step 1: Failing tests**
  - `test_unobserved_kelurahan_unscored`: a kelurahan half outside the valid area of a synthetic `MaskResult` gets `observed_share` < 0.5; one fully outside gets no row.
  - `test_fractions_exclude_built`: built pixels count in neither `observed_m2` nor `flooded_m2`.
  - `test_methods_tagged`: one synthetic pass and three synthetic MaskResults → three method values, schema-valid.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.** U-Net reads VV and VH at 10 m (`res=10`), predicts on the GPU, averages probability 2×2 onto the 20 m grid, thresholds at `unet_threshold`, then applies the same masks as Otsu (`valid`, `hand_ok`, cropland flag). Reference images are cached per pass under `data/events/<id>/sar/`.
- [ ] **Step 4: Run** tests — Expected: PASS. Live: `sar-event` for each of the four events — Expected: rows for all three methods on every pass (or a ledgered skip); record runtime, peak RAM and disk use.
- [ ] **Step 5: Commit** `feat(m2): event sar runs to kelurahan fractions`.

### Task 10: Event truth tables

**Files:**
- Create: `src/floodlens/validate/truth.py`, `tests/test_truth.py`, `docs/validation/truth/<event>_news.csv` (reviewed; only where a BPBD or news list names kelurahan), `docs/validation/truth/README.md` (source per row, how it was read)
- Modify: `__main__.py` (task `build-truth <event_id>`)

**Interfaces:**
- Consumes: `probes.fetch_petabencana_archive`, `probes.fetch_petabencana_floods_archive`, `parse_reports`, kelurahan layer, `static_layers` name matching (`_best`).
- Produces: `truth(event_id) -> pd.DataFrame` with columns `kelurahan_code`, `first_seen_at` (UTC), `n_reports`, `n_rt_areas`, `sources` (e.g. `"reports;floods"`); written to `docs/validation/truth/<event>.csv` (small; codes, times and counts only).

- [ ] **Step 1: Failing tests**
  - `test_reports_to_kelurahan` on `archive_bekasi_2025-03.json` → every row has a code from the kelurahan layer and `n_reports ≥ 1`.
  - `test_rt_areas_to_kelurahan` on `floods_archive_2020-01.json` → RT polygons counted in the kelurahan holding the polygon's representative point, `max_state ≥ 1` only.
  - `test_truth_has_no_personal_fields`: output columns are exactly the five above.
  - `test_news_csv_unmatched_name_raises` (an unmatched name stops with the name in the message).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement**; then research the news/BPBD kelurahan lists for `2021-02`, `2025-03`, `2026-01` (BPBD DKI posts and major outlets; one row per kelurahan with the source URL and date) and review each name against the kelurahan layer.
- [ ] **Step 4: Run** tests — Expected: PASS. Live: `build-truth` for all four events — Expected: kelurahan counts recorded in the ledger.
- [ ] **Step 5: Commit** `feat(m2): event truth tables`.

### Task 11: SAR Stage 2 and the v1 choice

**Files:**
- Create: `src/floodlens/validate/stage2.py`, `tests/test_stage2.py`, outputs `docs/validation/sar_stage2_local.csv`, `docs/validation/sar_gfm_agreement.csv`
- Modify: `config/method/v1.yaml` (`sar_mask` value and reason), `PRD.md` §15 (the choice), `__main__.py` (task `validate-stage2`)

**Interfaces:**
- Consumes: bronze `sar_kelurahan` of each event lake, truth CSVs, `vulnerability_inputs.parquet` (`built_ha`, `area_km2`) for the open-kelurahan set, metric functions, pass COGs.
- Produces: `stage2(events) -> pd.DataFrame` (`event, method, n_scored, tp, fp, fn, tn, precision, recall, f1, csi`); `agreement(events) -> pd.DataFrame` (`event, pass_time, method, csi_vs_gfm` over pixels valid in both); `choose_mask(stage2: pd.DataFrame, stage1: pd.DataFrame) -> str` — pooled F1 over all events, highest wins; on a tie (|ΔF1| < 0.01) the better Stage 1 CSI wins between `otsu` and `unet`, and `gfm` wins a tie against an own method (no Stage 1 score; keeps the proven product).

- [ ] **Step 1: Failing tests**
  - `test_scored_set_open_and_observed`: kelurahan with built share ≥ 0.5 or `observed_share` < 0.5 are excluded.
  - `test_flag_rule_matches_v1`: flagged iff `flood_fraction ≥ sar_flag_fraction` and `flooded_m2 ≥ sar_flag_min_m2`.
  - `test_choose_mask_tiebreaks`: (a) unet F1 0.60 vs otsu 0.40 → `unet`; (b) otsu 0.500 vs unet 0.505, Stage 1 otsu CSI higher → `otsu`; (c) gfm 0.50 vs unet 0.505 → `gfm`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement**; run live `validate-stage2` — Expected: both CSVs; the winner printed. Write the winner into `v1.yaml` `sar_mask` (reason = the pooled F1 numbers) and a §15 decision row. If `n_scored` for an event is < 10, the report says the event is too thin to rank on its own (ledger note).
- [ ] **Step 4: Run** all tests — Expected: PASS.
- [ ] **Step 5: Commit** `feat(m2): sar stage 2 and v1 mask choice`.

### Task 12: Event backfill with method v1

**Files:**
- Create: `src/floodlens/backfill.py`, `tests/test_backfill.py`, `dbt/models/staging/stg_sar_kelurahan.sql`
- Modify: `src/floodlens/ingest/imerg.py` + `probes.search_imerg_early` (optional `start`, `end` → CMR `temporal`, paging until exhausted), `src/floodlens/ingest/petabencana.py` (`ingest_archive(settings, con, start, end)`), `dbt/models/intermediate/int_kelurahan_evidence.sql` (the satellite CTE reads `stg_gfm_kelurahan` when `var('sar_mask') == 'gfm'`, otherwise `stg_sar_kelurahan` filtered to that method; output column names unchanged), `__main__.py` (task `backfill <event_id>`), `dbt/models/marts/_marts.yml` (unit test for the switch)

**Interfaces:**
- Consumes: `load_events`, `run_sar_event` output, rain adapter, `run_dbt`, `load_settings(run_ts, "v1")`.
- Produces: `backfill(event_id: str, step_hours: int = 1) -> Path` — sets `FLOODLENS_LAKE=data/events/<id>`, ingests rain (IMERG Early over the window + 24 h lead-in), PetaBencana report archive over the window (and GFM via `ingest` at `window_end`), then runs `run_dbt` once per hour of the window with method v1; returns the lake path. Gold `mart_kelurahan_status` partitions exist for every hour.

- [ ] **Step 1: Failing tests**
  - `test_replay_ignores_future_rows`: a seeded event lake (via `tests/lake_seed.py`) with one report at T+2 h and 40 mm rain at T+1 h → status at `run_ts = T` is `Tidak ada indikasi` for that kelurahan; at T+2 h it is not.
  - `test_imerg_temporal_param`: respx mock asserts the CMR request carries `temporal=<start>,<end>`.
  - dbt unit test `sat_source_follows_sar_mask` (otsu rows reach evidence when `sar_mask: otsu`; gfm rows when `gfm`).
- [ ] **Step 2: Run** `uv run pytest tests/test_backfill.py -v` and `dbt test --select test_type:unit` — Expected: FAIL.
- [ ] **Step 3: Implement**; run all four backfills — Expected: hourly gold partitions for every window hour; runtime per event recorded (if one dbt run takes > 30 s, rule `step_hours=3` and ledger it).
- [ ] **Step 4: Run** all checks — Expected: PASS.
- [ ] **Step 5: Commit** `feat(m2): event backfill with method v1`.

### Task 13: Status validation and report

**Files:**
- Create: `src/floodlens/validate/status.py`, `tests/test_validate_status.py`, `docs/validation/metrics.csv`, `docs/validation/report.md`, `web/src/data/validation.json`
- Modify: `__main__.py` (task `validate` = stage 2 tables + status metrics + JSON), `docs/method.md` (SAR section)

**Interfaces:**
- Consumes: gold `mart_kelurahan_status` of each event lake, truth CSVs, Stage 1/2 CSVs.
- Produces: `status_metrics(event_id) -> dict` with `hit_rate` (truth kelurahan reaching ≥ "Indikasi banjir" in the window), `precision`, `false_alarm_rate` (non-truth kelurahan flagged / all non-truth kelurahan), `lead_time_h` (median hours from the first "Waspada hujan" to `first_seen_at`, over truth kelurahan with a watch before the first report; `None` if none); `validation.json` = `{method_version, generated_at, stage1: [...], stage2: [...], agreement: [...], status: [...], sar_mask}` (numbers rounded to 3 dp).

- [ ] **Step 1: Failing tests** on a seeded two-kelurahan gold table: hit rate 1/1, false alarm 0/1, lead time 3.0 h; JSON keys exactly as above.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement**; run `python -m floodlens validate`; write `report.md` (events, passes, truth sources and their gaps, Stage 1, Stage 2, agreement, status metrics, the choice, limitations: sparse open-area truth, negatives are "no evidence found", U-Net domain shift from GEE σ⁰ to PC RTC γ⁰ and 10 m chips).
- [ ] **Step 4: Run** all checks — Expected: PASS.
- [ ] **Step 5: Commit** `docs(m2): validation report and metrics`.

### Task 14: Airflow docker-compose stack

**Files:**
- Create: `docker-compose.yml`, `docker/airflow.Dockerfile`, `airflow/dags/{static_layers,backfill_method,validate,hourly}.py`, `tests/test_dags.py`, `.env.example` additions (`AIRFLOW_UID`)
- Modify: `README.md` (Airflow section)

**Interfaces:**
- Consumes: the CLI tasks from Tasks 2–13.
- Produces: DAGs whose every task is a `BashOperator` running `python -m floodlens <task> [args]`:
  - `static_layers`: `build-static` → `build-vulnerability` → `build-sar-masks`;
  - `backfill_method`: params `event_id`, `method_version` → `sar-event` → `build-truth` → `backfill`;
  - `validate`: `validate-stage2` → `validate`;
  - `hourly`: `hourly`, **paused at creation** and writing to the local lake only (Actions owns the public run).

- [ ] **Step 1: Failing test** `test_dag_commands_are_cli_tasks`: parse each DAG file with `ast`, collect every `bash_command` string, assert each starts with `python -m floodlens ` and its task name is registered in the CLI parser; assert no DAG file defines a function other than the DAG body.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** after reading the current Airflow 3 docker-compose and BashOperator docs (web-fetch): LocalExecutor, Postgres 16, services api-server, scheduler, dag-processor, triggerer; image `FROM apache/airflow:3.x-python3.12` plus `uv pip install` of this package with group `sar` and CPU torch (`ml`); `./data`, `./config`, `./models` mounted; memory limits summing ≤ 6 GB.
- [ ] **Step 4: Run** `uv run pytest tests/test_dags.py -v` — Expected: PASS. Then `docker compose up -d` and `docker compose exec airflow-scheduler airflow dags list-import-errors` — Expected: no errors, 4 DAGs listed. Trigger `backfill_method` for `2025-03` and see it succeed in the UI; record peak container memory.
- [ ] **Step 5: Commit** `feat(m2): airflow docker-compose stack`.

### Task 15: Method tab

**Files:**
- Create: `web/src/components/MethodTab.tsx`, `web/src/components/TabBar.tsx`, `web/src/method.test.ts`
- Modify: `web/src/App.tsx`, `web/src/types.ts` (`Validation`), `web/src/i18n/{id,en}.json` (`tab.now`, `tab.method`, `method.*`), `web/src/index.css`, `web/tests/smoke.spec.ts`

**Interfaces:**
- Consumes: `web/src/data/validation.json` (imported at build time).
- Produces: tabs `Sekarang / Now` and `Metode / Method` only (History and Compare belong to M3); the Method tab shows the chosen SAR mask, the Stage 1 and Stage 2 tables (tabular numerals, `—` for null), status metrics per event, the passes and their AOI cover, the limitations list, and links to `docs/validation/report.md` and `docs/method.md` on GitHub. The disclaimer stays visible on both tabs.

- [ ] **Step 1: Failing tests**
  - vitest `formats metrics with dash for null` (`null` → `—`, 0.6234 → `0,623` in `id`, `0.623` in `en`).
  - Playwright `method tab shows the sar tables` at 1440 and 375 px: click `Metode`, see a table containing `CSI` and the chosen mask name; the disclaimer is visible; back on `Sekarang` the map renders.
- [ ] **Step 2: Run** `npm --prefix web run test` and the Playwright smoke — Expected: FAIL.
- [ ] **Step 3: Implement** with the existing chrome tokens; no hazard colours in the tables.
- [ ] **Step 4: Run** vitest, ESLint, Prettier, `vite build`, Playwright — Expected: all pass; look at both screenshots.
- [ ] **Step 5: Commit** `feat(m2): method tab`.

### Task 16: Done check

- [ ] Run the full suite (`uv run pytest -q`, ruff, ruff format --check, mypy, sqlfluff, `dbt build` on fixtures, web checks). Expected: all green.
- [ ] If `sar_mask` is not `gfm`: the hourly path must keep working without a GPU — rule in the ledger on how the live satellite layer uses the winner (a 6-hourly `satellite.yml` running `sar-latest` on CPU, or GFM kept live until M3) and record it in PRD §15. Do not ship a live own-mask path in this milestone without its own test.
- [ ] Ask before pushing to main and deploying (outward-facing). After approval: push, dispatch `ci.yml` and `deploy-web.yml`, open https://cloudbreak-atlas.pages.dev, check the Method tab at 1440 and 375 px.
- [ ] Mark M2 ✅ in PRD §12 with the date; update README (Method, validation, Airflow); commit `docs(m2): mark milestone done`.

---

## Self-review notes
- **Spec coverage (PRD §12 M2):** Airflow stack → Task 14; SAR masks → Task 2; Otsu → Tasks 3–4; U-Net → Tasks 5–6; GFM → Task 8; two-stage selection → Tasks 7, 11; four-event backfill → Tasks 9, 12; validation report and metrics table → Task 13; Method tab → Task 15; done condition → Task 16.
- **§9.4 metrics:** hit rate, precision, false alarm, lead time → Task 13; Stage 1 → Task 7; Stage 2 and GFM agreement → Task 11.
- **Type names** used across tasks: `Grid`, `PassRef`, `Scene`, `MaskResult`, `Counts`, `Tile` (existing in `ingest/gfm.py`).
