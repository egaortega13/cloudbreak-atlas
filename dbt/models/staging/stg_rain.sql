-- Missing rain is not zero rain: NaN and negative source values become NULL.
with src as (
    {{ bronze("rain",
        "null::timestamptz as obs_start, null::timestamptz as obs_end, null::double as cell_lon,
        null::double as cell_lat, null::double as rain_mm, null::varchar as provider") }}
)

select
    obs_start,
    obs_end,
    provider,
    round(cell_lon, 2) as cell_lon,
    round(cell_lat, 2) as cell_lat,
    case when isnan(rain_mm) or rain_mm < 0 then null else rain_mm end as rain_mm
from src
-- An event replay hides each half-hour until IMERG Early would have published it.
where
    obs_end > {{ run_ts() }} - interval 8 day
    and obs_end <= {{ run_ts() }} - to_hours({{ var("replay_rain_latency_hours", 0) }})
qualify row_number() over (partition by cell_lon, cell_lat, obs_end order by run_ts desc) = 1
