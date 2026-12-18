-- One row per kelurahan: the evidence that method v0 combines into a status.
-- Rain windows end at the newest rain period available (IMERG Early arrives ~4.6 h late);
-- the rain source's staleness is judged separately in mart_source_status.
-- A window is complete only if its non-NULL periods cover it fully; otherwise NULL.
with kel as (
    select * from {{ ref("stg_kelurahan") }}
),

rain as (
    select * from {{ ref("stg_rain") }}
),

rain_end as (
    select max(obs_end) as t from rain
),

rain_cells as (
    select
        rain.cell_lon,
        rain.cell_lat,
        sum(rain.rain_mm) filter (where rain.obs_end > rain_end.t - interval 3 hour) as mm_3h,
        sum(epoch(rain.obs_end - rain.obs_start)) filter (
            where rain.obs_end > rain_end.t - interval 3 hour and rain.rain_mm is not null
        ) as covered_3h_s,
        sum(rain.rain_mm) as mm_24h,
        sum(epoch(rain.obs_end - rain.obs_start)) filter (
            where rain.rain_mm is not null
        ) as covered_24h_s
    from rain
    cross join rain_end
    where rain.obs_end > rain_end.t - interval 24 hour
    group by rain.cell_lon, rain.cell_lat
),

warnings as (
    select distinct kel.kelurahan_code
    from kel
    inner join {{ ref("stg_warnings") }} as w
        on
            st_intersects(kel.geometry, w.geom)
            and w.sent_at <= {{ run_ts() }}
            and {{ run_ts() }} < w.expires_at
),

reports as (
    select
        kel.kelurahan_code,
        count(*) as n
    from kel
    inner join {{ ref("stg_reports") }} as r
        on
            st_within(st_point(r.lon, r.lat), kel.geometry)
            and r.observed_at > {{ run_ts() }} - to_hours({{ var("reports_window_hours") }})
    group by kel.kelurahan_code
),

gfm as (
    select
        kelurahan_code,
        flood_fraction,
        flooded_m2,
        acquired_at
    from {{ ref("stg_gfm_kelurahan") }}
    where acquired_at >= {{ run_ts() }} - to_hours({{ var("gfm_max_age_hours") }})
    qualify row_number() over (partition by kelurahan_code order by acquired_at desc) = 1
)

select
    kel.kelurahan_code,
    gfm.flood_fraction as gfm_flood_fraction,
    gfm.flooded_m2 as gfm_flooded_m2,
    gfm.acquired_at as gfm_acquired_at,
    case when rc.covered_3h_s >= 3 * 3600 then rc.mm_3h end as rain_3h_mm,
    case when rc.covered_24h_s >= 24 * 3600 then rc.mm_24h end as rain_24h_mm,
    warnings.kelurahan_code is not null as warning_active,
    coalesce(reports.n, 0) as report_count_6h
from kel
left join rain_cells as rc on kel.cell_lon = rc.cell_lon and kel.cell_lat = rc.cell_lat
left join warnings on kel.kelurahan_code = warnings.kelurahan_code
left join reports on kel.kelurahan_code = reports.kelurahan_code
left join gfm on kel.kelurahan_code = gfm.kelurahan_code
