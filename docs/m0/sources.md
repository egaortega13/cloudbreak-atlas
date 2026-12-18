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
  - There is **no siaga level on the page**. Siaga would come from the official per-post thresholds, as a static table.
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
