-- depends_on: {{ ref("stg_gfm_kelurahan") }}
-- depends_on: {{ ref("stg_sar_kelurahan") }}
-- depends_on: {{ ref("stg_vulnerability_inputs") }}
-- Newest satellite flood evidence per kelurahan, from the mask the method's `sar_mask`
-- names: GFM products (live ingest), or one of our own SAR methods where the pass observed
-- enough of the kelurahan's open area (less is partial evidence, not a dry result).
with sat as (
    {% if var("sar_mask", "gfm") == "gfm" %}
        select
            g.kelurahan_code,
            g.flood_fraction,
            g.flooded_m2,
            g.acquired_at
        from {{ ref("stg_gfm_kelurahan") }} as g
        -- GFM cannot see water between buildings: in a mostly built-up kelurahan its "dry"
        -- is no evidence. Unknown built share (no vulnerability build yet) keeps the row.
        left join {{ ref("stg_vulnerability_inputs") }} as v
            on g.kelurahan_code = v.kelurahan_code
        where
            v.kelurahan_code is null
            or v.built_ha * 1e4 / nullif(v.area_m2, 0)
            < {{ var("open_built_share_max", 1.0) }}
    {% else %}
        select
            kelurahan_code,
            flood_fraction,
            flooded_m2,
            acquired_at
        from {{ ref("stg_sar_kelurahan") }}
        where
            method = '{{ var("sar_mask") }}'
            and observed_share >= {{ var("observed_share_min") }}
    {% endif %}
)

select
    kelurahan_code,
    flood_fraction,
    flooded_m2,
    acquired_at
from sat
where acquired_at >= {{ run_ts() }} - to_hours({{ var("gfm_max_age_hours") }})
qualify row_number() over (partition by kelurahan_code order by acquired_at desc) = 1
