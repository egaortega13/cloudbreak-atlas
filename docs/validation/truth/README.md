# Flood truth per validation event

`<event>.csv` is built by `python -m floodlens build-truth <event>` and holds only
kelurahan codes, the first report time (UTC), counts and the source kinds. No report text,
names or photos.

| Column | Meaning |
|---|---|
| `kelurahan_code` | Kemendagri code of the kelurahan layer |
| `first_seen_at` | First PetaBencana report in the kelurahan during the event window (UTC); empty when only news names it |
| `n_reports` | Distinct PetaBencana reports inside the kelurahan in the window |
| `n_news` | Rows of the reviewed news list naming the kelurahan |
| `sources` | `reports`, `news` or `reports;news` |

## Sources

- **PetaBencana `reports/archive`** for ID-JK, ID-JB and ID-BT over the event window in
  `config/validation_events.yaml` (CC BY-NC 4.0).
- **Reviewed news lists**, `<event>_news.csv`, one row per kelurahan a BPBD-quoted article names
  as flooded; each row keeps its article URL. Names are matched to the kelurahan layer within
  their kab/kota (and kecamatan when given); an unmatched name stops the build.
  - `2020-01`: detik.com, 1 Jan 2020 (BPBD/area list). Streets, toll roads and estates without a
    kelurahan were left out.
  - `2021-02`: CNN Indonesia, 21 Feb 2021 07:00 WIB (JAKI/BPBD, 33 RW).
  - `2025-03`: Katadata and Metro TV, 4 Mar 2025 (BPBD Kota and Kabupaten Bekasi). One row,
    "Setiamekar, Tambun Utara", was dropped: Tambun Utara has no Setiamekar (the fuzzy match
    picked Satriamekar), and Setiamekar, Tambun Selatan, is already listed.
  - `2026-01`: Republika/Antara, 24 Jan 2026 morning (BPBD DKI, 90 RT).

## Not used

PetaBencana `floods/archive` (518 BPBD-entered areas for 1-4 Jan 2020) returns only
`area_id`, state and time. The API serves area polygons only for areas flooded *now*
(`/floods`), and the area table is not published, so the 2020 areas cannot be placed in a
kelurahan (checked 2026-12-19).

## Limits

Truth is "evidence found", not a complete census: a kelurahan with no report and no news row
is treated as not flooded, so precision is a lower bound and the false-alarm rate an upper bound.
