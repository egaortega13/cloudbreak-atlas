{{ config(location=gold_location("kelurahan_status")) }}

-- Method v0 status and confidence per kelurahan (PRD §9.3). Thresholds: config/method/v0.yaml.
with ev as (
    select * from {{ ref("int_kelurahan_evidence") }}
),

stale as (
    select coalesce(bool_or(is_stale), true) as reports_or_rain_stale
    from {{ ref("mart_source_status") }}
    where source in ('rain', 'petabencana_reports')
),

flags as (
    select
        ev.*,
        stale.reports_or_rain_stale,
        coalesce(
            ev.rain_3h_mm >= {{ var("rain_3h_watch_mm") }}
            or ev.rain_24h_mm >= {{ var("rain_24h_watch_mm") }}
            or ev.warning_active,
            false
        ) as rain_watch,
        ev.report_count_6h >= 1 as report_flag,
        coalesce(
            ev.gfm_flood_fraction >= {{ var("gfm_flag_fraction") }}
            and ev.gfm_flooded_m2 >= {{ var("gfm_flag_min_m2") }},
            false
        ) as gfm_flag
    from ev
    cross join stale
),

status as (
    select
        *,
        case
            when
                (report_flag and gfm_flag)
                or report_count_6h >= {{ var("reports_confirm_min") }}
                then 3
            when report_flag or gfm_flag then 2
            when rain_watch then 1
            else 0
        end as status,
        rain_watch::int + report_flag::int + gfm_flag::int as agree
    from flags
)

select
    kelurahan_code,
    {{ run_ts() }} as run_ts,
    status,
    rain_3h_mm,
    rain_24h_mm,
    warning_active,
    report_count_6h,
    gfm_flood_fraction,
    gfm_flooded_m2,
    gfm_acquired_at,
    case
        when reports_or_rain_stale or (status = 0 and rain_3h_mm is null) then 0
        when agree >= 2 or (status = 0 and gfm_acquired_at is not null) then 2
        else 1
    end as confidence,
    '{{ var("method_version") }}' as method_version
from status
