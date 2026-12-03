"""Contract of the Airflow DAG source, checked without importing Airflow."""

from __future__ import annotations

import ast
from pathlib import Path

DAG_FILE = Path(__file__).resolve().parents[1] / "dags" / "cnpj_market.py"
PIPELINE_ROOTS = {"cnpj_intel", "duckdb", "pyarrow", "psycopg", "psycopg2"}


def _tree() -> ast.Module:
    return ast.parse(DAG_FILE.read_text(encoding="utf-8"))


def _module_level_import_roots(tree: ast.Module) -> set[str]:
    roots: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def _task_names(tree: ast.Module) -> set[str]:
    # The task functions live inside the `with DAG(...) as dag:` block, so walk the whole tree.
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and getattr(decorator.func, "id", None) == "task":
                names.add(node.name)
    return names


def test_dag_parses_without_pipeline_dependencies() -> None:
    tree = _tree()
    offending = _module_level_import_roots(tree) & PIPELINE_ROOTS
    assert offending == set(), (
        "module-level imports would break parsing in the Airflow core image: "
        f"{sorted(offending)}; move them inside the task body"
    )


def test_dag_declares_the_mapped_task_graph() -> None:
    assert _task_names(_tree()) == {"source_archives", "build_silver", "build_gold", "build_mart"}
