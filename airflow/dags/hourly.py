"""The hourly pipeline against the local lake only. GitHub Actions owns the public run, so this
DAG is created paused; unpause it to run the monitor from this machine."""

from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

with DAG(
    "hourly",
    schedule="@hourly",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    tags=["floodlens"],
    default_args={"cwd": "/opt/floodlens"},
):
    BashOperator(task_id="hourly", bash_command="python -m floodlens hourly")
