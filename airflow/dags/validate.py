"""Stage 2 SAR scoring and the v1 choice, then status metrics and the validation JSON."""

from datetime import timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

with DAG(
    "validate",
    schedule=None,
    catchup=False,
    tags=["floodlens"],
    default_args={"cwd": "/opt/floodlens", "retries": 2, "retry_delay": timedelta(minutes=2)},
):
    stage2 = BashOperator(
        task_id="validate_stage2", bash_command="python -m floodlens validate-stage2"
    )
    status = BashOperator(task_id="validate", bash_command="python -m floodlens validate")
    stage2 >> status
