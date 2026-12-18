{{ config(location=gold_location("source_status")) }}

-- Freshness per source. Event-driven sources are fresh when their last run succeeded,
-- even with 0 rows (Review Focus 2); rain and gauges must also have recent observations.
{% set sources = ["rain", "bmkg_cap", "petabencana_reports", "bpbd_gauges", "gfm"] %}

with sources as (
    select
        source,
        max_age_hours
    from (
        values
        {% for s in sources %}
                ('{{ s }}', {{ var("max_age_" ~ s) }}){{ "," if not loop.last }}
        {% endfor %}
    ) as v (source, max_age_hours)
),

runs as (
    select
        source,
        max(run_at) filter (where status = 'ok') as last_success_at
    from {{ ref("stg_ingest_runs") }}
    group by source
),

observed as (
    select
        'rain' as source,
        max(obs_end) as observed_max
    from {{ ref("stg_rain") }}
    union all
    select
        'bpbd_gauges' as source,
        max(observed_at) as observed_max
    from {{ ref("stg_gauges") }}
    union all
    select
        'petabencana_reports' as source,
        max(observed_at) as observed_max
    from {{ ref("stg_reports") }}
    union all
    select
        'bmkg_cap' as source,
        max(sent_at) as observed_max
    from {{ ref("stg_warnings") }}
    union all
    select
        'gfm' as source,
        max(acquired_at) as observed_max
    from {{ ref("stg_gfm_kelurahan") }}
)

select
    s.source,
    r.last_success_at,
    o.observed_max as last_observed_at,
    s.max_age_hours,
    {{ run_ts() }} as run_ts,
    coalesce(
        r.last_success_at is null
        or r.last_success_at < {{ run_ts() }} - to_hours(s.max_age_hours)
        or (
            s.source in ('rain', 'bpbd_gauges')
            and (
                o.observed_max is null
                or o.observed_max < {{ run_ts() }} - to_hours(s.max_age_hours)
            )
        ),
        true
    ) as is_stale
from sources as s
left join runs as r on s.source = r.source
left join observed as o on s.source = o.source
