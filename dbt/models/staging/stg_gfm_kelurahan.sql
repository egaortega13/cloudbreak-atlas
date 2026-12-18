-- Filled by the GFM ingest (M1 Task 11); empty until then.
with src as (
    {{ bronze("gfm_kelurahan",
        "null::varchar as product_id, null::varchar as kelurahan_code,
        null::timestamptz as acquired_at, null::double as flood_fraction,
        null::double as flooded_m2") }}
)

select
    product_id,
    kelurahan_code,
    acquired_at,
    flood_fraction,
    flooded_m2
from src
where acquired_at > {{ run_ts() }} - interval 8 day and acquired_at <= {{ run_ts() }}
qualify row_number() over (partition by product_id, kelurahan_code order by run_ts desc) = 1
