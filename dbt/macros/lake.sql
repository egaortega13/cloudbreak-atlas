{# Run timestamp of this pipeline run (UTC, start of the hour). #}
{% macro run_ts() %}'{{ var("run_ts") }}'::timestamptz{% endmacro %}

{# All bronze partitions of a table, or a typed empty relation when none exist yet. #}
{% macro bronze(table, empty_columns) %}
    {% if var("has_" ~ table) %}
        select *
        from read_parquet(
            '{{ var("lake_root") }}/bronze/{{ table }}/**/*.parquet',
            hive_partitioning = true,
            union_by_name = true
        )
    {% else %}
        select
            {{ empty_columns }},
            null::varchar as run_ts
        where false
    {% endif %}
{% endmacro %}

{# Gold location for this run: {lake_root}/gold/<name>/run_ts=YYYYMMDDTHH/part.parquet #}
{% macro gold_location(name) %}
    {{- var("lake_root") ~ "/gold/" ~ name ~ "/run_ts=" ~ var("run_partition") ~ "/part.parquet" -}}
{% endmacro %}
