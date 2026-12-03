"""Verify a GitDagBundle task can import the sibling project source."""

from __future__ import annotations

import importlib
import sys
from datetime import datetime
from pathlib import Path

from airflow.sdk import DAG, task

with DAG(
    dag_id="git_bundle_smoke",
    description="Check committed GitDagBundle source visibility in a worker.",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
    tags=["smoke", "git-bundle"],
) as dag:

    @task
    def verify_source() -> dict[str, str]:
        dag_file = Path(__file__).resolve()
        source = dag_file.parent.parent / "src"
        sys.path.insert(0, str(source))
        module = importlib.import_module("cnpj_intel")
        expected = source / "cnpj_intel" / "__init__.py"
        if Path(module.__file__).resolve() != expected:
            raise RuntimeError(f"Expected {expected}, imported {module.__file__}")
        result = {
            "dag_file": str(dag_file),
            "module_file": str(module.__file__),
            "python_version": sys.version,
        }
        print(result)
        return result

    verify_source()
