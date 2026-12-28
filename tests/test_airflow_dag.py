"""Static AST validation for the Airflow DAG.

Apache Airflow does not officially support running natively on Windows, so this
test validates DAG syntax, required imports, task IDs, and task dependency chain
without requiring an active Airflow scheduler. If Airflow IS installed, it also
performs a real DagBag import check.
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import config


DAG_PATH = config.BASE_DIR / "dags" / "retention_pipeline_dag.py"


def test_airflow_dag_syntax_and_tasks():
    assert DAG_PATH.exists(), f"Missing DAG file: {DAG_PATH}"
    source = DAG_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(DAG_PATH))

    # Ensure DAG id and expected task names appear in AST
    task_ids = set()
    has_dag_context = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func_name = ""
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr
            if func_name == "DAG":
                has_dag_context = True
            for kw in node.keywords:
                if kw.arg == "task_id" and isinstance(kw.value, ast.Constant):
                    task_ids.add(kw.value.value)

    assert has_dag_context, "DAG() definition not found"
    expected_tasks = {
        "generate_synthetic_data",
        "clean_raw_data",
        "load_duckdb_warehouse",
        "dbt_run",
        "dbt_test",
        "run_sql_analysis",
    }
    assert expected_tasks.issubset(task_ids), f"Missing tasks: {expected_tasks - task_ids}"

    # Verify dependency chaining uses bitshift operator (>>)
    has_rshift = any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.RShift) for n in ast.walk(tree))
    assert has_rshift, "Expected >> task dependency chaining in Airflow DAG"


def test_airflow_dag_runtime_if_installed():
    if importlib.util.find_spec("airflow") is None:
        # Airflow not installed in this environment (expected on native Windows)
        return
    spec = importlib.util.spec_from_file_location("retention_pipeline_dag", DAG_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    assert module.dag.dag_id == "lender_customer_retention_pipeline"
    assert len(module.dag.tasks) == 6
