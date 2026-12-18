with src as (
    {{ bronze("petabencana_reports",
        "null::varchar as report_id, null::timestamptz as observed_at, null::double as lon,
        null::double as lat, null::bigint as depth_cm, null::varchar as source_url") }}
)

select
    report_id,
    observed_at,
    lon,
    lat,
    depth_cm,
    source_url
from src
where observed_at > {{ run_ts() }} - interval 8 day and observed_at <= {{ run_ts() }}
qualify row_number() over (partition by report_id order by run_ts desc) = 1
