with src as (
    {{ bronze("bmkg_warnings",
        "null::varchar as warning_id, null::varchar as event, null::varchar as severity,
        null::timestamptz as sent_at, null::timestamptz as expires_at,
        null::varchar as geometry_wkt") }}
)

select
    warning_id,
    event,
    severity,
    sent_at,
    expires_at,
    st_geomfromtext(geometry_wkt) as geom
from src
where expires_at > {{ run_ts() }} - interval 8 day and sent_at <= {{ run_ts() }}
qualify row_number() over (partition by warning_id order by run_ts desc) = 1
