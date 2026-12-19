-- depends_on: {{ ref("stg_gfm_kelurahan") }}
-- depends_on: {{ ref("stg_sar_kelurahan") }}
-- Newest satellite flood evidence per kelurahan, from the mask the method's `sar_mask`
-- names: GFM products (live ingest), or one of our own SAR methods where the pass observed
-- enough of the kelurahan's open area (less is partial evidence, not a dry result).
with sat as (
    {% if var("sar_mask", "gfm") == "gfm" %}
        select
            kelurahan_code,
            flood_fraction,
            flooded_m2,
            acquired_at
        from {{ ref("stg_gfm_kelurahan") }}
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
