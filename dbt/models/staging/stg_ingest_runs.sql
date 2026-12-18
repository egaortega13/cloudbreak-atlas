-- One row per source and run; `source` and `run_ts` come from the hive partition path.
with src as (
    {{ bronze("_runs",
        "null::varchar as source, null::varchar as status, null::bigint as rows,
        null::varchar as error, null::timestamptz as run_at,
        null::timestamptz as finished_at") }}
)

select
    source,
    status,
    rows,
    error,
    run_at,
    finished_at
from src
where run_at <= {{ run_ts() }}
qualify row_number() over (partition by source, run_at order by finished_at desc) = 1
