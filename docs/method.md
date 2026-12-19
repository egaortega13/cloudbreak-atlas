# Method notes

## Flood vulnerability (method `vulnerability_v1`, M1.5)

The "Kerentanan" map layer ranks every kelurahan in Jabodetabek by how much a flood would hurt it. It follows the index of **Perka BNPB No. 2/2012** (*Pedoman Umum Pengkajian Risiko Bencana*), the regulation BPBDs use for their risk assessments. Every weight, class threshold and unit value is in [`config/method/vulnerability_v1.yaml`](../config/method/vulnerability_v1.yaml), each with a reason and a source (regulation page or dataset URL).

### Vulnerability, not risk
Perka defines risk as hazard × vulnerability ÷ capacity. Capacity is a questionnaire per region, and hazard is what the rest of this site shows hour by hour. **We compute only vulnerability.** A "high" kelurahan is one where a flood would affect more people, property and land. It is not a prediction that it will flood. The map legend repeats this ("bukan risiko").

### The index
Flood vulnerability = 0.40 social + 0.25 economic + 0.25 physical + 0.10 environmental (Perka Lampiran p. 39).

| Component | Indicators (weight inside the component) | Our input |
|---|---|---|
| Social | population density 60 %; sex ratio, poverty, disability, age ratio 10 % each | WorldPop 2025 age–sex 100 m; BPS poverty (proxy, below); BPS disability (province) |
| Economic | productive land 60 %; GRDP 40 % | WorldCover cropland × one rice season per ha; BPS PDRB allocated by built-up area |
| Physical | houses 40 %; public facilities 30 %; critical facilities 30 % | Overture buildings and places × unit-value floors |
| Environmental | protected forest 30 %, natural forest 30 %, mangrove 10 %, shrub 10 %, swamp 20 % | WorldCover classes 10, 20, 90, 95 |

Each indicator scores 0.333, 0.666 or 1 by its Perka class (low, medium, high). The components and the index are weighted sums, and the index is classed with the 0.333 / 0.666 bounds BNPB uses.

### What "relatif" means
Perka's absolute classes saturate in a metropolis: almost every kelurahan has more than 1,000 people per km², so almost everything is "high". The map therefore shows a **relative class**:
1. Rank each raw indicator across all 1,505 kelurahan (percentile).
2. Combine the ranks with the same Perka weights.
3. Split the result into thirds: Rendah, Sedang, Tinggi.

A "Tinggi" kelurahan is in the most vulnerable third of Jabodetabek. That is a comparison inside the region, not an absolute level. The popover also shows the faithful Perka class and score.

### Deviations from Perka at kelurahan level
| Problem | What we do |
|---|---|
| Perka's absolute classes saturate in Jabodetabek | Show the relative class (above); keep the Perka class in the popover |
| Poverty is not published below kab/kota | BPS kab/kota poverty rate × (the kelurahan's share of buildings under 40 m² ÷ the population-weighted share in its kab/kota). The population-weighted mean of the proxy equals the BPS rate, so it only redistributes poverty inside a kab/kota. Labelled "proksi" |
| Disability is published only per province | BPS Long Form SP2020 province prevalence (type 3, age 5+), constant inside a province |
| Perka prices assets but gives no unit prices | Cited floors: BNPB's grant for a severely damaged house, per building and per facility; one rice season per ha of cropland. They affect only the Perka class |
| GRDP is per kab/kota | Allocated to kelurahan by WorldCover built-up area |
| WorldCover has one tree class | Tree cover feeds both the protected-forest and natural-forest indicators |
| Sex ratio | BNPB's formula, male ÷ female × 100. It is about 100 everywhere, so it saturates like density; the relative class absorbs it |
| Capacity | Not computed (see above) |

### Pipeline
- `python -m floodlens build-vulnerability` (yearly) writes `static/vulnerability_inputs.parquet`, one row of raw indicators per kelurahan.
- The dbt mart `mart_kelurahan_vulnerability` scores it on every run and carries `method_version`.
- Publish writes `vulnerability.json`; the web app joins it to the kelurahan tiles by feature-state.

### Sanity check
The poverty proxy is compared with the official slum-RW list in [validation/vulnerability_sanity.md](validation/vulnerability_sanity.md).

## Satellite flood mask (method `v1`, M2)

Sentinel-1 radar sees through cloud, so it is the one source that can show standing water during a storm. Method v1 compares three ways of turning a radar pass into a flood mask and keeps the one that scores best against what actually flooded. Every threshold is in [`config/method/v1.yaml`](../config/method/v1.yaml) with its reason.

### Inputs
- Sentinel-1 RTC backscatter (VV and VH) from Microsoft Planetary Computer. Only AOI windows are read from the cloud-optimised GeoTIFFs, never whole scenes, at the 20 m overview.
- One grid for everything: EPSG:32748 (UTM 48S), 20 m, 5552 × 5551 pixels over the AOI.
- A static mask stack on the same grid: height above nearest drainage (HAND, from FABDEM), JRC permanent water, and ESA WorldCover built-up and cropland.

### The three masks
| Mask | How it works |
|---|---|
| Otsu | Change detection. Log-ratio of the flood pass against the median of the same track's July–September passes of the previous year. A threshold per 256 px tile, kept only where the tile is clearly bimodal (Ashman D ≥ 2 from a two-Gaussian fit) and both classes hold at least 10 %. Water must also be darker than −15 dB. A tile with no clear split gives no flood, never a threshold fitted to noise. |
| U-Net | A ResNet-34 U-Net trained on the 252 hand-labelled Sen1Floods11 chips, VV and VH only, run at 10 m and averaged to 20 m. Probability ≥ 0.5 is water. |
| GFM | The Copernicus Global Flood Monitoring product for the same pass, resampled to the grid. |

The same exclusions apply to all three: pixels above 15 m HAND and permanent water are never flood, and built-up pixels are "not assessed", because radar cannot see water between buildings. A flooded cropland pixel is kept but flagged, since paddy fields are often wet by design.

Live, the site uses GFM's per-kelurahan flood fraction as GFM publishes it: only GFM's own exclusion layer applies, not our HAND and permanent-water masks. What the live status does share with Stage 2 is the open-land rule: GFM is ignored in a kelurahan whose built-up share is 50 % or more. So Stage 2 scores a slightly stricter GFM than the one running live, which can flag a little more water on high ground or in permanent ponds.

### Choosing the mask (two stages)
1. **Stage 1, Sen1Floods11 test split** (90 chips, per pixel). This compares our two methods on labelled data. GFM is not in that dataset.
2. **Stage 2, local events** (per kelurahan). For every validation event, a kelurahan is scored only if it is mostly open land (built-up share < 50 %) and the pass observed at least half of that open land. It is flagged when ≥ 5 % of the observed area and ≥ 1 ha is flooded. All three methods are scored on the same set of kelurahan.

The mask with the highest F1 over all events wins. If two are within 0.01, Stage 1 CSI breaks a tie between Otsu and U-Net, and GFM wins a tie against either. Agreement with GFM per pixel is reported, but it never decides. The winner is `sar_mask` in `v1.yaml`. Results are in [validation/report.md](validation/report.md).

### Event replay
Each validation event is replayed into its own lake (`data/events/<id>`). Rain comes from the IMERG Early archive and reports from the PetaBencana archive. Then dbt runs once per hour of the window, as the live site would have. Staging keeps only rows observed at or before each hour. Rain is held back 5 h, IMERG Early's publication delay, so no hour sees anything from its future. Historical BMKG warnings and gauge readings are not available, so the replay never shows them.

### Pipeline
- `build-sar-masks` writes the static mask stack once.
- `sar-event <id>` runs the three masks on each pass of an event.
- `build-truth <id>` writes the event's truth table.
- `backfill <id>` runs the hourly replay.
- `validate-stage1`, `validate-stage2` and `validate` write `docs/validation/` and `web/src/data/validation.json`.
- Airflow runs these as DAGs (see the README).
