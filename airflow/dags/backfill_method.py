"""Replay one validation event with method v1: SAR masks, truth table, hourly backfill."""

from datetime import timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

# The event id reaches bash through env, never rendered into the command (Airflow docs).
ENV = {"EVENT_ID": "{{ params.event_id }}"}

with DAG(
    "backfill_method",
    schedule=None,
    catchup=False,
    tags=["floodlens"],
    default_args={"cwd": "/opt/floodlens", "retries": 2, "retry_delay": timedelta(minutes=2)},
    params={
        "event_id": Param(
            "2025-03", type="string", enum=["2020-01", "2021-02", "2025-03", "2026-01"]
        )
    },
):
    sar = BashOperator(
        task_id="sar_event",
        bash_command='python -m floodlens sar-event "$EVENT_ID"',
        env=ENV,
        append_env=True,
    )
    truth = BashOperator(
        task_id="build_truth",
        bash_command='python -m floodlens build-truth "$EVENT_ID"',
        env=ENV,
        append_env=True,
    )
    backfill = BashOperator(
        task_id="backfill",
        bash_command='python -m floodlens backfill "$EVENT_ID"',
        env=ENV,
        append_env=True,
    )
    sar >> truth >> backfill
