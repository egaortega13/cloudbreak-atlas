-- Our own SAR masks (and GFM under the same masks) per pass and kelurahan, written by
-- `floodlens sar-event` into an event lake. Only passes at or before run_ts.
with src as (
    {{ bronze("sar_kelurahan",
        "null::timestamptz as pass_time, null::varchar as method,
        null::varchar as kelurahan_code, null::double as observed_share,
        null::double as flood_fraction, null::double as flooded_m2") }}
)

select
    pass_time as acquired_at,
    method,
    kelurahan_code,
    observed_share,
    flood_fraction,
    flooded_m2
from src
where pass_time > {{ run_ts() }} - interval 8 day and pass_time <= {{ run_ts() }}
qualify row_number() over (
    partition by method, pass_time, kelurahan_code order by run_ts desc
) = 1
