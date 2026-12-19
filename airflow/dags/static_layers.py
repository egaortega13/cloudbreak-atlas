"""Static layers: kelurahan, vulnerability inputs, SAR mask stack. Run on demand."""

from datetime import timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

with DAG(
    "static_layers",
    schedule=None,
    catchup=False,
    tags=["floodlens"],
    default_args={"cwd": "/opt/floodlens", "retries": 2, "retry_delay": timedelta(minutes=2)},
):
    static = BashOperator(task_id="build_static", bash_command="python -m floodlens build-static")
    vuln = BashOperator(
        task_id="build_vulnerability", bash_command="python -m floodlens build-vulnerability"
    )
    masks = BashOperator(
        task_id="build_sar_masks", bash_command="python -m floodlens build-sar-masks"
    )
    static >> vuln >> masks
