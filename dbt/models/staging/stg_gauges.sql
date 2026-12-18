with src as (
    {{ bronze("bpbd_gauges",
        "null::varchar as gauge_id, null::varchar as gauge_name, null::timestamptz as observed_at,
        null::double as lon, null::double as lat, null::bigint as level_cm,
        null::bigint as siaga") }}
)

select
    gauge_id,
    gauge_name,
    observed_at,
    lon,
    lat,
    level_cm,
    siaga
from src
where observed_at > {{ run_ts() }} - interval 8 day and observed_at <= {{ run_ts() }}
qualify row_number() over (partition by gauge_id, observed_at order by run_ts desc) = 1
