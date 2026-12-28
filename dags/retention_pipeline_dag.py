"""Airflow DAG orchestrating the Lender Customer Retention Pipeline.

Task dependency graph:
    generate_synthetic_data
        >> clean_raw_data
        >> load_duckdb_warehouse
        >> dbt_run
        >> dbt_test
        >> run_sql_analysis

NOTE:
Apache Airflow is designed to run on Linux/macOS (or Docker/WSL2).
On native Windows, this DAG is validated statically via AST/structural unit tests
in tests/test_airflow_dag.py. To execute it in Airflow, mount this repo inside a
Linux Airflow environment with PROJECT_ROOT set to the repo path.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator


PROJECT_ROOT = Path(os.environ.get("RETENTION_PIPELINE_ROOT", Path(__file__).resolve().parent.parent))
DBT_DIR = PROJECT_ROOT / "dbt_project"


def _run_generate() -> None:
    import sys

    sys.path.insert(0, str(PROJECT_ROOT))
    from src.generate_data import main as generate_main

    generate_main()


def _run_clean() -> None:
    import sys

    sys.path.insert(0, str(PROJECT_ROOT))
    from src.clean_data import run_cleaning

    run_cleaning()


def _run_load() -> None:
    import sys

    sys.path.insert(0, str(PROJECT_ROOT))
    from src.load_warehouse import load_warehouse

    load_warehouse()


def _run_analysis() -> None:
    import sys

    sys.path.insert(0, str(PROJECT_ROOT))
    from src.run_analysis import run_analysis

    run_analysis()


default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="lender_customer_retention_pipeline",
    default_args=default_args,
    description="End-to-end synthetic bank retention pipeline: load, clean, dbt run, dbt test, analyze.",
    schedule="@weekly",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    tags=["retention", "banking", "duckdb", "dbt", "portfolio"],
) as dag:
    generate_synthetic_data = PythonOperator(
        task_id="generate_synthetic_data",
        python_callable=_run_generate,
    )

    clean_raw_data = PythonOperator(
        task_id="clean_raw_data",
        python_callable=_run_clean,
    )

    load_duckdb_warehouse = PythonOperator(
        task_id="load_duckdb_warehouse",
        python_callable=_run_load,
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=(
            f"dbt run --project-dir '{DBT_DIR}' --profiles-dir '{DBT_DIR}'"
        ),
        env={"RETENTION_DUCKDB_PATH": str(PROJECT_ROOT / "warehouse" / "retention.duckdb")},
        append_env=True,
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=(
            f"dbt test --project-dir '{DBT_DIR}' --profiles-dir '{DBT_DIR}'"
        ),
        env={"RETENTION_DUCKDB_PATH": str(PROJECT_ROOT / "warehouse" / "retention.duckdb")},
        append_env=True,
    )

    run_sql_analysis = PythonOperator(
        task_id="run_sql_analysis",
        python_callable=_run_analysis,
    )

    (
        generate_synthetic_data
        >> clean_raw_data
        >> load_duckdb_warehouse
        >> dbt_run
        >> dbt_test
        >> run_sql_analysis
    )
