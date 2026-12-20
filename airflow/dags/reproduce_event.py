"""Reproduce one validation event from its public replay seed, with no source accounts:
download and verify the seed, replay it hour by hour (method v1), compare with the published
metrics. A mismatch fails the run; there are no retries, so it is never hidden."""

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

# The event id reaches bash through env, never rendered into the command (Airflow docs).
ENV = {"EVENT_ID": "{{ params.event_id }}"}

with DAG(
    "reproduce_event",
    schedule=None,
    catchup=False,
    tags=["floodlens"],
    default_args={"cwd": "/opt/floodlens", "retries": 0},
    params={"event_id": Param("2025-03", type="string", enum=["2025-03"])},
):
    seed = BashOperator(
        task_id="seed",
        bash_command='python -m floodlens seed "$EVENT_ID"',
        env=ENV,
        append_env=True,
    )
    backfill = BashOperator(
        task_id="backfill",
        bash_command='python -m floodlens backfill "$EVENT_ID" --replay-only',
        env=ENV,
        append_env=True,
    )
    check = BashOperator(
        task_id="check_event",
        bash_command='python -m floodlens check-event "$EVENT_ID"',
        env=ENV,
        append_env=True,
    )
    seed >> backfill >> check
