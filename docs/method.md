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
