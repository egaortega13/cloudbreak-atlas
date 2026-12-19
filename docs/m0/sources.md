# M0 source verification

Checked on 2026-12-19 (WIB) from the development laptop. Live tests: `uv run pytest -m live tests/live`.
Fixtures live under `tests/fixtures/<source>/`. Personal fields are stripped by `strip_personal`, and the strip is enforced by `tests/test_fixtures_clean.py`.

## PetaBencana.id reports — ✅ verified
- **Endpoint:** `GET https://data.petabencana.id/reports?admin={ID-JK|ID-JB|ID-BT}&disaster=flood&timeperiod={seconds ≤ 604800}&geoformat=geojson`
  - The response is wrapped: `{"statusCode":200,"result":<FeatureCollection>}`. Without `geoformat=geojson` it returns TopoJSON.
  - Report fields we keep: `pkey`, `created_at` (ISO, UTC `Z`), `report_data.flood_depth` (cm), `tags.region_code` (kab/kota, 4 digits), `url` (report id) and the point geometry.
  - Fields we drop: `text`, `image_url`, `title`, `partner_*`.
- **Archive:** `GET /reports/archive?admin=…&start=<ISO+offset>&end=<ISO+offset>&geoformat=geojson` works. It returned **28 reports** in ID-JB for 3–6 Mar 2025, the Bekasi flood, which makes it usable as validation truth.
- **Volume:** only **3** flood reports in ID-JK in the last 7 days (12–19 Dec 2026). Reports are sparse, so they are strong evidence when present and no evidence when absent.
- **Auth:** none. Latency: real time.
- **Licence:** CC BY-NC 4.0 for non-commercial use, with attribution linked to petabencana.id (EULA, docs.petabencana.id/master-1/end-user-license-agreement).
- **Fixtures:** `petabencana/reports.json` (3 features), `petabencana/archive_bekasi_2025-03.json` (5 features).

## PetaBencana.id flood gauges — ⚠ empty
- **Endpoint:** `GET /floodgauges?admin=ID-JK&geoformat=geojson` returns 200 with **0 features**. The result is the same with no `admin` and with `timeperiod=604800`.
- **Conclusion:** the gauge feed is not populated, so it cannot be the primary gauge source the PRD planned. Fixture: `petabencana/gauges.json` (empty).
- **Also found:** `GET /floods?admin=ID-JK&minimum_state=1` returns flooded-area polygons per RW, with a state (Jakarta only). Not in the PRD; see "Questions for the user".

## BPBD DKI water level — ✅ works, ⚠ licence unclear
- **Endpoint:** `GET https://bpbd.jakarta.go.id/waterlevel` is server-rendered HTML; the table is parsed by `parse_bpbd_levels`.
- **Content:** 12 posts: Bendung Katulampa, Pos Depok, Manggarai BKB, PA. Karet, Pos Krukut Hulu, Pos Pesanggrahan, Pos Angke Hulu, Waduk Pluit, Pasar Ikan - Laut, Pos Cipinang Hulu, Pos Sunter Hulu, Pulo Gadung.
  - Each post has a level in cm (can be negative, for example Waduk Pluit −185) and a weather code: M, T or MT. The time column is WIB `HH:MM`.
  - ~~There is no siaga level on the page.~~ **Corrected in M1:** each reading's `<td>` has class `siaga1`…`siaga4`, and the page legend (`panlegend`) maps them to Siaga I–IV. `parse_bpbd_levels` returns it as `siaga`. Columns are newest-first (e.g. `02:00, 01:00, 00:00`).
  - A date picker (`tgl`) suggests history per date. Not tested yet.
- **Auth:** none.
- **Licence / terms:** none found on the page. **Needs a decision from the user.**
- **Fixture:** `bpbd/waterlevel.html` (94 KB).

## BMKG forecast per kelurahan — ✅ verified (URL changed)
- **Endpoint:** `GET https://www.bmkg.go.id/publik/cuaca/{adm4}`, with adm4 as `NN.NN.NN.NNNN`. The older `api.bmkg.go.id/publik/prakiraan-cuaca?adm4=` 301-redirects here.
- **Content:** `lokasi` (adm1–adm4, names, lon/lat) and `data[0].cuaca` (3-hourly steps with `utc_datetime`, `local_datetime`, `weather`, `weather_desc`/`_en`, `t`, `hu`, `tcc`, `ws`).
  - **No precipitation amount**, only a weather category, so it is context only, not a rain input.
- **Freshness:** `analysis_date` 12:00 UTC; served via Cloudflare with `max-age=3600`.
- **Licence:** free; BMKG must be credited.
- **Fixture:** `bmkg/forecast_3171011001.json`.

## BMKG nowcast warnings (CAP) — ✅ verified
- **Index:** `GET https://www.bmkg.go.id/alerts/nowcast/id` (RSS 2.0). There were 16 items at the time of the check. Each `<link>` points to a CAP 1.2 XML file: `…/alerts/nowcast/id/{CODE}_alert.xml`.
- **CAP fields:** `identifier`, `sent`, `effective` and `expires` (all `+07:00`), `event` ("Hujan Lebat dan Petir"), `severity`, `areaDesc` (province), several `<polygon>` elements in **"lat,lon lat,lon …"** order, and kecamatan names in `<description>`.
  - Polygons allow a direct spatial match to kelurahan, with no name matching.
- `signature.bmkg.go.id` and `data.bmkg.go.id/DataMKG/MEWS/` are behind a Cloudflare challenge (403). Not usable.
- **Licence:** free; BMKG must be credited.
- **Fixtures:** `bmkg/cap_index.xml`, `bmkg/cap_alert_CJB20261218006.xml`.

## Sentinel-1 over Jabodetabek — ✅ verified (revisit slower than the PRD assumed)
Measured with `search_s1_rtc` (Planetary Computer `sentinel-1-rtc`) and cross-checked against CDSE STAC `sentinel-1-grd` (anonymous search; it rate-limits, so retry after 45 s), for 24 Jun – 19 Dec 2026. Coverage is computed per **pass**, merging the slices of one orbit on one date (`pass_coverage`).

| Track | Direction | Passes | AOI coverage | Time (UTC) |
|---|---|---|---|---|
| 98 | ascending | 15 | 100 % | ~11:14 (18:14 WIB) |
| 47 | descending | 5 | 100 % | ~22:33 (05:33 WIB) |
| 149 | descending | 13 | 7 % (east edge) | ~22:25 |

- **Platform:** only **Sentinel-1D** acquires over the AOI after the June 2026 reconfiguration. Sentinel-1A covered the same 3 tracks before that (Jan–Jun: 59 slices). There is no Sentinel-1C coverage here.
- **Revisit of a full-AOI image: median 8 days, maximum 12 days** (20 passes). Counting any overlap, including the 7 % edge track: median 4 days.
  - This is slower than PRD §6's "2–6 days", which strengthens the multi-source framing.
- **Latency:** the CDSE `published` time minus acquisition time has a median of **3.6 h** and p90 of 6.3 h (53 products). The Planetary Computer had the same latest scene (15 Dec) as CDSE at check time. PC items carry no `created` field, so PC latency cannot be measured directly.
- **Processing cost:** one VV slice read with `read_s1_window` (AOI window, overview 0 = **20 m**) gives 30.8 M px (123 MB float32) in ~2–2.5 min over home internet, with **peak RSS 0.47 GB**. It is well inside the laptop limits, and nothing is stored but the window.
- **Licence:** Copernicus Sentinel data, free and open. The Planetary Computer RTC product is CC BY 4.0.

## Tiling and basemaps — ✅ verified
- **Vector tiles:** the **GDAL 3.12 bundled with pyogrio writes PMTiles directly** (`gdf.to_file(path, driver="PMTiles", layer="kelurahan", dataset_options={"MINZOOM": "7", "MAXZOOM": "13"})`). A 50-polygon probe produced 65 KB, and it reads back. **No Docker or tippecanoe is needed** for kelurahan or flood-extent tiles.
- **Protomaps basemap:** the daily planet builds are listed at `https://build-metadata.protomaps.dev/builds.json`. The latest is `20261218.pmtiles` (v4.15.2, 140 GB planet). A Jabodetabek extract needs the `pmtiles extract` CLI (go-pmtiles). Docker Desktop was not running in M0. **Measured in M1 (2026-12-19):** `go-pmtiles extract` of build `20261218` with `--bbox=106.30,-6.90,107.30,-5.90 --maxzoom=15` gives **148 MB** (10,705 tiles; 45 range requests, 156 MB transferred, ~1.5 min). That is above the Cloudflare Pages 25 MiB per-file limit, so the basemap is served from R2. The kelurahan layer (`dist/static/kelurahan.pmtiles`, z7–13) is 3.9 MB. Licence: ODbL (OpenStreetMap), with © OpenStreetMap / Protomaps attribution.
- **EOX Sentinel-2 cloudless:** WMTS capabilities at `https://tiles.maps.eox.at/wmts/1.0.0/WMTSCapabilities.xml` list the layers `s2cloudless-2025_3857` (latest) and `s2cloudless-2024_3857`. Licence for the 2016+ mosaics: CC BY-NC-SA 4.0, with attribution "Sentinel-2 cloudless – https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2025)".

## Admin boundaries (adm4) — ✅ verified, ⚠ needs a code crosswalk
- **Dataset:** HDX COD-AB Indonesia, `idn_admin_boundaries.gdb.zip` (219 MB, layer `idn_admin4`, EPSG:4326). Source: BPS, versions valid 2020-04-01…2025-10-30, HDX update 2026-12-18. Licence **CC BY-IGO** (attribution).
- **Fields:** `adm4_name`, `adm4_srcid` (BPS code, e.g. `ID3173010001`), `adm3_name`, `adm2_srcid` (`ID3173`), `adm2_name`, `area_sqkm`. The `adm*_pcode` fields are OCHA codes (`IDN.011.004.001.001`).
- **In scope:** filtered by BPS kab codes `3171–3175, 3201, 3216, 3271, 3275, 3276, 3603, 3671, 3674` (Kepulauan Seribu 3101 excluded), giving **1,505 features**.
- **Join-key problem:** BMKG and PetaBencana use **Kemendagri** codes (`31.71.01.1001`); HDX uses **BPS** codes. The structures differ (BPS 4+3+3 against Kemendagri 2+2+2+4), and the DKI kab/kota codes are reordered (BPS 3173 Jakarta Pusat = Kemendagri 31.71). A BPS-derived code is rejected by BMKG.
- **Crosswalk:** match names within kab → kecamatan → desa against the Kemendagri code list (`crosswalk()` in `floodlens.feasibility`).
  - Code list: `cahyadsn/wilayah` `db/wilayah.sql`, MIT licence, from Kepmendagri No 300.2.2-2138/2025. Raw: `https://raw.githubusercontent.com/cahyadsn/wilayah/master/db/wilayah.sql`.
  - **Result: 1,432 / 1,505 (95.1 %) unique matches, 0 duplicates.** The Kemendagri list has 1,502 adm4 codes in scope.
  - **BMKG check:** 5 / 5 random matched codes returned a forecast for the same kab/kec/desa (e.g. `31.71.07.1003` Karet Tengsin, `32.01.14.2011` Karehkel).
  - **Unmatched (73):** spelling variants (`Tanjung Priuk`/`Priok`, `Papango`/`Papanggo`, `Gunung Bunder 1`/`Satu`) and non-administrative polygons (`Danau Sunter Dll`). M1 adds fuzzy matching plus a small reviewed override CSV.
  - **M1 result (2026-12-19): 1,502 / 1,505 (99.8 %), 0 duplicates** (`python -m floodlens build-static`). Exact names, then fuzzy (difflib ≥ 0.85, unique best) with a fuzzy kecamatan fallback (`Kelapa Nunggal`/`Klapanunggal`, `Tanah Sereal`/`Sareal`) and trailing numbers compared as digits (`Cibatok 1` = `Cibatok I`). 9 overrides in `config/kelurahan_overrides.csv`, each the only unassigned code in its kecamatan and checked against the BMKG forecast point for that code. Left as `bps-…`: `Danau Sunter`, `Danau Sunter Dll` (lake polygons) and `Prepedan` (BPS special-area code `…888`; Kalideres has no free Kemendagri code).

## PetaBencana.id flooded areas (`floods`) — ⚠ live feed inactive, ✅ 2020 archive (added to the PRD on 2026-12-19)
- **Live:** `GET /floods?admin=ID-JK&minimum_state=1&geoformat=geojson` returns RT polygons with `state` (1–4, BPBD-entered) and `last_updated`, plus admin attributes. On 2026-12-19 it held **1 area, last updated 2024-09-27**, so the live feed is effectively inactive. `minimum_state=0` returns an error body.
- **Archive:** `GET /floods/archive?admin=ID-JK&start=…&end=…` returns `[{area_id, last_updated, max_state}]`.
  - **1–4 Jan 2020: 518 areas** (max_state 1–4), which is ground truth for the 2020 validation event.
  - Mar 2025 and Jan 2026 return only 5 entries last updated in 2022, so **there is no BPBD area data for the 2025/2026 events**. Those events are validated with crowd reports (`reports/archive`) and BPBD/news RT lists.
- **Licence:** as PetaBencana (CC BY-NC 4.0, attribution).
- **Fixtures:** `petabencana/floods.json`, `petabencana/floods_archive_2020-01.json`.

## Static layers — ✅ downloadable (HEAD checks in `tests/live`)
| Layer | URL pattern (AOI tiles) | Size | Licence |
|---|---|---|---|
| ESA WorldCover 2021 v200 (10 m) | `esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{S06E105,S09E105}_Map.tif` | 36 + 36 MB | CC BY 4.0 |
| JRC Global Surface Water occurrence v1.4 (30 m) | `storage.googleapis.com/global-surface-water/downloads2021/occurrence/occurrence_100E_0Nv1_4_2021.tif` | 52 MB | CC BY 4.0 (Pekel et al. 2016) |
| FABDEM v1.2 (30 m bare-earth) | `data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/S10E100-N00E110_FABDEM_V1-2.zip` | 679 MB zip (10°×10°; keep only the AOI tiles) | CC BY-NC-SA 4.0 |
| WorldPop 2025 constrained (100 m) | `data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/IDN/v1/100m/constrained/idn_pop_2025_CN_100m_R2025A_v1.tif` | 169 MB (whole Indonesia; clip to the AOI) | CC BY 4.0 |

## Rainfall — re-checked live on 2026-12-19 (after JAXA's suspension)
- **JAXA GSMaP — ⛔ suspended.** `earth.jaxa.jp/service-status/en.html` (published 2026-12-09) lists *Global Rainfall Watch (GSMaP)*, *GSMaP Now* and the FTP host `hokusai.eorc.jaxa.jp` as suspended after unauthorized access. JAXA's press release dates the takedown to 2026-11-18; there is no restart date. Live check: `sharaku.eorc.jaxa.jp/GSMaP/` serves "Service Unavailable" and `hokusai.eorc.jaxa.jp` times out.
- **JAXA Earth API — ⛔ not usable.** It is up, and its STAC (`data.earth.jaxa.jp/stac/cog/v1/catalog.json`) carries `JAXA.EORC_GSMaP_standard.Gauge.v6_hourly` (hourly COGs, the gauge-adjusted *standard* product, which lags by days) and `JAXA.EORC_GSMaP_NRT.Gauge.Ext.00Z-23Z.v6_daily`. Both stop at **2026-11-15 23Z** and **2026-11-17** respectively, so the upstream processing is halted too. Licence field: "proprietary".
- **G-Portal — untested.** Listed as "available as usual" and `www.gportal.jaxa.jp` answers. GSMaP NRT hourly is distributed there by SFTP after registration. Given that the JAXA Earth API feeds stalled, it is probably stalled as well. Check it only if IMERG fails.
- **NASA GPM IMERG Early V07 (`GPM_3IMERGHHE`) — primary, ⚠ token pending.**
  - Granule list: CMR `cmr.earthdata.nasa.gov/search/granules.umm_json?short_name=GPM_3IMERGHHE&version=07&sort_key=-start_date` is anonymous (`probes.search_imerg_early`; fixture `tests/fixtures/imerg/cmr_granules.json`).
  - Grid: 0.1°, half-hourly; files `3B-HHR-E.MS.MRG.3IMERG.YYYYMMDD-SHHMMSS-EHHMMSS.MMMM.V07C.HDF5` under `data.gesdisc.earthdata.nasa.gov/data/GPM_L3/GPM_3IMERGHHE.07/YYYY/DOY/`.
  - **Latency (measured):** first publication (CMR `ProviderDates` Insert) minus the end of the half-hour, 100 granules from 2026-12-16 11:30Z to 2026-12-18 13:00Z: min 4.4 h, **median 4.6 h**, p90 4.9 h, max 4.9 h. CMR `revision-date` is not the publication time, because reissued granules get a later date.
  - **Access (verified M1, 2026-12-19):** needs an Earthdata Login bearer token (`EARTHDATA_TOKEN`), the authorised "NASA GESDISC DATA ARCHIVE" app and the accepted GES DISC EULA; without them both HTTPS and OPeNDAP answer 403 `EULA Acceptance Failure` (a token issued before acceptance also failed; a new token worked). We read Cloud OPeNDAP (the CMR `OPENDAP DATA` URL + `.dap.csv?dap4.ce=/Grid/precipitation[0][2863:2872][831:840];/Grid/lon[…];/Grid/lat[…]`): 10 × 10 AOI cells, ~1 KB, ~2 s. Grid: `precipitation[time][lon][lat]` in mm/hr, cell centres from -179.95 / -89.95 at 0.1°, `_FillValue` -9999.9.
  - **Out-of-order publication:** at 01:10Z on 19 Dec the newest half-hour was 18:00Z, but 14:30, 15:30, 16:00, 16:30 and 17:30 were not yet listed. The ingest therefore re-checks the whole 32 h window each run.
  - Licence: NASA open data, no restrictions; cite GES DISC.

## Credential-gated — ⛔ blocked (deferred to M1 by the user on 2026-12-19)
- **NASA GPM IMERG Early** (rain): ✅ verified in M1 (2026-12-19); see *Rainfall* below.
- **Copernicus GFM** (satellite flood extent): ✅ verified in M1 (2026-12-19). `POST /auth/login` (email, password) gives a bearer token; `GET /aoi/{aoi}/products?time=range&from=&to=` lists products (`product_time` is UTC without an offset, `cell_code` is the S1 scene); `GET /download/scene-product/{cell_code}/{aoi}` returns a public ownCloud link to a ~23 MB zip with one GeoTIFF set per Equi7 300 km tile (EPSG:4326, ~20 m). `ENSEMBLE_FLOOD`: 0 dry, 1 flood, 255 no data; `ENSEMBLE_EXCLAYER`: 1 = not classifiable. The per-product download (`/download/product/{id}/{user}`) holds only one tile. 15 Dec 2026 pass: 2 frames, 1,553 kelurahan rows, 20.5 km² flooded, ingest 62 s.
- **Cloudflare R2** (storage; DuckDB `r2://` write): needs an account and keys. Not tested.

## BPS kab/kota inputs for vulnerability (M1.5, 2026-12-19)
`config/bps_kabkota.csv`, validated by `BpsKabkotaSchema`. Values read from the BPS PDFs (the BPS table pages render with JavaScript).
- **Poverty (P0), 2025:** *Data dan Informasi Kemiskinan Kabupaten/Kota 2025*, Tabel 2.1, pp. 16-17.
- **GRDP at current prices, 2024 (very preliminary):** *Produk Domestik Regional Bruto Kabupaten/Kota di Indonesia 2020–2024*, Tabel 11 (DKI), 12 (Jawa Barat), 16 (Banten); billion rupiah × 10⁹.
- **Disability, 2022:** *Potret Penyandang Disabilitas di Indonesia: Hasil Long Form SP2020*, Lampiran 11 p. 119: type 3 ("a lot of difficulty or cannot", the Washington Group cut-off), age 5+, **province level only** (DKI 1.37 %, Jawa Barat 1.22 %, Banten 0.95 %).
- Kemendagri codes: 31.71 Jakarta Pusat, 31.72 Utara, 31.73 Barat, 31.74 Selatan, 31.75 Timur.

## Overture buildings and places (M1.5, 2026-12-19)
- Release **2026-12-16.0**, pinned in `config/sources.yaml` `overture.release`. `fetch_overture` reads `s3://overturemaps-us-west-2/release/<release>/theme={buildings,places}/…` anonymously (region us-west-2) with a predicate on the `bbox` struct, so DuckDB skips the row groups outside the AOI.
- **Buildings:** 9,445,287 in the AOI bbox, kept as centroid points plus `area_m2` (footprint area in EPSG:32748), not as polygons, so the per-kelurahan join fits in 16 GB RAM. `overture_buildings.parquet` is 385 MB. Median footprint 65 m², mean 102 m²; 25.7 % are under 40 m².
- **Places:** 524,764 (`id`, `category` = `basic_category`, point); `overture_places.parquet` is 17.5 MB. `basic_category` is the stable category field in current releases (the old `categories` struct is gone). The facility groups are in `config/method/vulnerability_v1.yaml` `facility_categories`.
- Run time 404 s for both themes on home broadband.
- Licences: buildings ODbL, places CDLA-Permissive 2.0.

## WorldPop age–sex bands (M1.5, 2026-12-19)
- R2025A, 2025, IDN, 100 m, constrained: `…/AgeSex_structures/Global_2015_2030/R2025A/2025/IDN/v1/100m/constrained/idn_{band}_2025_CN_100m_R2025A_v1.tif`.
- The server advertises `Accept-Ranges` but refuses range reads (`/vsicurl`: "Range downloading not supported"). `fetch_worldpop_band` therefore downloads each national band (~163 MB, ~15 min at ~0.2 MB/s), clips the AOI window to a tiled deflate GeoTIFF in `data/lake/static/worldpop/`, and deletes the national file. Peak extra disk: one band.
- 10 bands: `T_F`, `T_M` (per-sex totals) and both-sex `t_00`, `t_01`, `t_65`, `t_70`, `t_75`, `t_80`, `t_85`, `t_90`. Clipped sizes 2.7–3.1 MB each, **29 MB in total** (cap 2 GB).
- AOI total: 32.8 M people over the 1,505 kelurahan.
