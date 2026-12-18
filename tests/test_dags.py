"""AST contract and real Airflow 3.4.0 DagBag tests for DAGs under dags/ and dags_classic/."""

from __future__ import annotations

import ast
import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import cosmos.settings
import pytest
from airflow.dag_processing.dagbag import DagBag
from airflow.sdk.definitions.timetables.trigger import CronTriggerTimetable

REPO_ROOT = Path(__file__).resolve().parents[1]
DAGS_DIR = REPO_ROOT / "dags"
DAGS_ERROS_DIR = DAGS_DIR / "erros"
DAGS_CLASSIC_DIR = REPO_ROOT / "dags_classic"
EXPECTED_DAG_FILES = {
    "synthetic_smoke.py",
    "git_bundle_smoke.py",
    "cnpj_pipeline.py",
    "cnpj_isolated_audit.py",
    "cnpj_mart_metrics.py",
    "exemplo_basico_taskflow.py",
}
EXPECTED_ERROR_DAG_FILES = {
    "diagnostico_oom.py",
    "diagnostico_erro_codigo.py",
    "diagnostico_timeout.py",
    "diagnostico_pod_k8s.py",
    "diagnostico_import_error.py",
}
EXPECTED_DAG_IDS = {
    "synthetic_smoke",
    "git_bundle_smoke",
    "cnpj_pipeline",
    "cnpj_isolated_audit",
    "cnpj_mart_metrics",
    "exemplo_basico_taskflow",
}
EXPECTED_ERROR_DAG_IDS = {
    "diagnostico_oom",
    "diagnostico_erro_codigo",
    "diagnostico_timeout",
    "diagnostico_pod_k8s",
    "diagnostico_import_error",
}
# Authoring-style comparison DAGs: classic `with DAG(...)` instead of `@dag`.
EXPECTED_CLASSIC_DAG_FILES = {
    "cnpj_pipeline_classic.py",
    "exemplo_basico_classic.py",
}
EXPECTED_CLASSIC_DAG_IDS = {
    "cnpj_pipeline_classic",
    "exemplo_basico_classic",
}
EXPECTED_MART_ASSET_URI = (
    "postgres://postgres.data.svc.cluster.local:5432/warehouse/marts/fct_mercado_cnpj"
)
DISALLOWED_TOP_LEVEL_IMPORTS = {"duckdb", "psycopg", "httpx", "requests"}


def _dag_files(directory: Path) -> list[Path]:
    return sorted(p for p in directory.glob("*.py") if p.name != "__init__.py")


def _top_level_import_roots(tree: ast.Module) -> set[str]:
    roots: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def _has_dag_decorator(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            if isinstance(target, ast.Name) and target.id == "dag":
                return True
            if isinstance(target, ast.Attribute) and target.attr == "dag":
                return True
    return False


def _has_with_dag_context(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.With):
            continue
        for item in node.items:
            ctx = item.context_expr
            if isinstance(ctx, ast.Call):
                func = ctx.func
                if (isinstance(func, ast.Name) and func.id == "DAG") or (
                    isinstance(func, ast.Attribute) and func.attr == "DAG"
                ):
                    return True
    return False


def _has_sys_path_insert(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "insert":
            val = func.value
            if (
                isinstance(val, ast.Attribute)
                and val.attr == "path"
                and isinstance(val.value, ast.Name)
                and val.value.id == "sys"
            ):
                return True
    return False


def _has_top_level_io_calls(tree: ast.Module) -> bool:
    forbidden_calls = {"open_connection", "connect", "get", "post", "urlopen"}
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for node in ast.walk(stmt):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name) and func.id in forbidden_calls:
                return True
            if isinstance(func, ast.Attribute) and func.attr in forbidden_calls:
                return True
    return False


def test_dags_directory_matches_expected_set() -> None:
    assert {p.name for p in _dag_files(DAGS_DIR)} == EXPECTED_DAG_FILES
    assert {p.name for p in _dag_files(DAGS_ERROS_DIR)} == EXPECTED_ERROR_DAG_FILES
    assert {p.name for p in _dag_files(DAGS_CLASSIC_DIR)} == EXPECTED_CLASSIC_DAG_FILES


@pytest.mark.parametrize(
    "dag_file",
    _dag_files(DAGS_DIR) + _dag_files(DAGS_ERROS_DIR) + _dag_files(DAGS_CLASSIC_DIR),
    ids=lambda p: f"{p.parent.name}/{p.name}",
)
def test_dag_ast_contract(dag_file: Path) -> None:
    source = dag_file.read_text(encoding="utf-8")
    assert "5861" not in source
    assert "/opt/course" not in source

    tree = ast.parse(source, filename=str(dag_file))
    if dag_file.parent == DAGS_CLASSIC_DIR:
        assert _has_with_dag_context(tree), f"{dag_file.name} must use `with DAG(...) as dag`"
        assert not _has_dag_decorator(tree), f"{dag_file.name} must not use the @dag decorator"
    else:
        assert _has_dag_decorator(tree), f"{dag_file.name} must define at least one @dag"
        assert not _has_with_dag_context(tree), f"{dag_file.name} must not use `with DAG(...)`"
    assert not _has_sys_path_insert(tree), f"{dag_file.name} must not call sys.path.insert"

    top_imports = _top_level_import_roots(tree)
    assert top_imports & DISALLOWED_TOP_LEVEL_IMPORTS == set(), (
        f"{dag_file.name} imports disallowed runtime/network libs at top level"
    )
    assert not _has_top_level_io_calls(tree), (
        f"{dag_file.name} must not execute DB/network calls at module top level"
    )


def _load_pipeline_module(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setenv("AIRFLOW__CORE__LOAD_EXAMPLES", "False")
    monkeypatch.setenv("AIRFLOW__COSMOS__ENABLE_CACHE_DBT_LS", "false")
    monkeypatch.setattr(cosmos.settings, "enable_cache_dbt_ls", False)
    spec = importlib.util.spec_from_file_location(
        "dags_cnpj_pipeline_under_test", DAGS_DIR / "cnpj_pipeline.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("params_month", "expected"),
    [("", "2026-09"), ("2026-11", "2026-11")],
    ids=["blank-month-falls-back-to-interval", "explicit-month-wins"],
)
def test_resolve_month_derives_backfill_month(
    params_month: str, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_pipeline_module(monkeypatch)
    context = {
        "params": {"month": params_month},
        "data_interval_start": datetime(2026, 9, 1, tzinfo=UTC),
    }
    assert module._resolve_month(context) == expected


def test_airflow_dagbag_parses_all_dags_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AIRFLOW__CORE__LOAD_EXAMPLES", "False")
    monkeypatch.setenv("AIRFLOW__COSMOS__ENABLE_CACHE_DBT_LS", "false")
    monkeypatch.setattr(cosmos.settings, "enable_cache_dbt_ls", False)

    bag = DagBag(dag_folder=str(DAGS_DIR))
    assert bag.import_errors == {}
    assert set(bag.dags.keys()) == EXPECTED_DAG_IDS | EXPECTED_ERROR_DAG_IDS

    classic_bag = DagBag(dag_folder=str(DAGS_CLASSIC_DIR))
    assert classic_bag.import_errors == {}
    assert set(classic_bag.dags.keys()) == EXPECTED_CLASSIC_DAG_IDS

    for dag_id, dag_obj in {**bag.dags, **classic_bag.dags}.items():
        assert dag_obj.catchup is False, f"{dag_id} must set catchup=False"
        assert dag_obj.start_date is not None, f"{dag_id} must have start_date"
        assert dag_obj.start_date.tzinfo is not None, f"{dag_id} start_date must be tz-aware"
        utcoffset = dag_obj.start_date.utcoffset()
        assert utcoffset is not None
        assert utcoffset.total_seconds() == 0

    pipeline_dag = bag.dags["cnpj_pipeline"]
    required_tasks = {
        "resolve_sources",
        "load_raw_archive",
        "dbt_warehouse.dbt_producer_watcher",
        "dbt_warehouse.dbt_test",
        "publish_mart_asset",
    }
    assert required_tasks.issubset(set(pipeline_dag.task_ids))
    assert int(pipeline_dag.default_args["retries"]) >= 2
    assert pipeline_dag.default_args["retry_exponential_backoff"] is True

    # Native Airflow 3 Backfill (`airflow backfill create`, UI Backfill) needs a real timetable.
    assert getattr(pipeline_dag, "schedule", None) == "@monthly"
    assert isinstance(pipeline_dag.timetable, CronTriggerTimetable)
    # Backfill must never fan out into concurrent runs: parallel `dbt build` runs collide on
    # PostgreSQL table-rename DDL, and catchup from 2025-01-01 would flood the cluster.
    assert pipeline_dag.catchup is False
    assert pipeline_dag.max_active_runs == 1
    # Reruns/clears of historical runs must stay pinned to the DAG Bundle version that
    # started the run instead of silently re-executing old months on newer code.
    assert getattr(pipeline_dag, "rerun_with_latest_version", None) is False
    assert "backfill" in pipeline_dag.tags

    publish_task = pipeline_dag.get_task("publish_mart_asset")
    outlet_uris = [getattr(outlet, "uri", None) for outlet in publish_task.outlets]
    assert EXPECTED_MART_ASSET_URI in outlet_uris

    classic_pipeline_dag = classic_bag.dags["cnpj_pipeline_classic"]
    assert getattr(classic_pipeline_dag, "schedule", None) is None
    assert classic_pipeline_dag.catchup is False
    assert classic_pipeline_dag.is_paused_upon_creation is True
    assert required_tasks.issubset(set(classic_pipeline_dag.task_ids))
    classic_publish_task = classic_pipeline_dag.get_task("publish_mart_asset")
    classic_outlet_uris = [getattr(outlet, "uri", None) for outlet in classic_publish_task.outlets]
    assert EXPECTED_MART_ASSET_URI in classic_outlet_uris

    # Classic vs TaskFlow comparison DAGs must expose the very same 4 task IDs.
    comparison_task_ids = {"inicio", "gerar_lote", "processar_lote", "resumo"}
    for comparison_dag in (
        classic_bag.dags["exemplo_basico_classic"],
        bag.dags["exemplo_basico_taskflow"],
    ):
        assert getattr(comparison_dag, "schedule", None) is None
        assert comparison_dag.catchup is False
        assert comparison_dag.is_paused_upon_creation is True
        assert set(comparison_dag.task_ids) == comparison_task_ids

    metrics_dag = bag.dags["cnpj_mart_metrics"]
    schedule = getattr(metrics_dag, "schedule", None)
    assert isinstance(schedule, list)
    scheduled_uris = [getattr(item, "uri", None) for item in schedule]
    assert EXPECTED_MART_ASSET_URI in scheduled_uris


@pytest.fixture
def parsed_bag(monkeypatch: pytest.MonkeyPatch) -> DagBag:
    monkeypatch.setenv("AIRFLOW__CORE__LOAD_EXAMPLES", "False")
    monkeypatch.setenv("AIRFLOW__COSMOS__ENABLE_CACHE_DBT_LS", "false")
    monkeypatch.setattr(cosmos.settings, "enable_cache_dbt_ls", False)
    return DagBag(dag_folder=str(DAGS_DIR))


def test_diagnostico_dags_common_contract(parsed_bag: DagBag) -> None:
    assert parsed_bag.import_errors == {}
    for dag_id in sorted(EXPECTED_ERROR_DAG_IDS):
        dag_obj = parsed_bag.dags[dag_id]
        assert getattr(dag_obj, "schedule", None) is None
        assert dag_obj.catchup is False
        assert dag_obj.is_paused_upon_creation is True
        assert "diagnostico" in dag_obj.tags


def test_diagnostico_oom_task_resources(parsed_bag: DagBag) -> None:
    dag_obj = parsed_bag.dags["diagnostico_oom"]
    task_obj: Any = dag_obj.get_task("alocar_ate_oom")
    assert task_obj.retries == 0
    assert getattr(task_obj.on_finish_action, "value", task_obj.on_finish_action) == "keep_pod"
    assert task_obj.container_resources is not None
    assert task_obj.container_resources.limits["memory"] == "64Mi"


def test_diagnostico_pod_k8s_imagepull_failure(parsed_bag: DagBag) -> None:
    dag_obj = parsed_bag.dags["diagnostico_pod_k8s"]
    task_obj: Any = dag_obj.get_task("executar_imagem_inexistente")
    assert task_obj.startup_timeout_seconds == 45
    assert getattr(task_obj.on_finish_action, "value", task_obj.on_finish_action) == "keep_pod"
    assert task_obj.image is not None
    assert task_obj.image.endswith("cnpj-intel-imagem-inexistente:v999")


def test_diagnostico_timeout_execution_timeout(parsed_bag: DagBag) -> None:
    dag_obj = parsed_bag.dags["diagnostico_timeout"]
    task_obj: Any = dag_obj.get_task("executar_consulta_lenta")
    assert task_obj.execution_timeout == timedelta(seconds=15)
    assert task_obj.retries == 0


def test_diagnostico_erro_codigo_retry(parsed_bag: DagBag) -> None:
    dag_obj = parsed_bag.dags["diagnostico_erro_codigo"]
    task_obj: Any = dag_obj.get_task("validar_schema_cnpj")
    assert task_obj.retries == 1


def test_diagnostico_import_error_breaks_parsing_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CNPJ_SIMULAR_IMPORT_ERROR", "1")
    spec = importlib.util.spec_from_file_location(
        "dags_diagnostico_import_error_under_test",
        DAGS_ERROS_DIR / "diagnostico_import_error.py",
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with pytest.raises(ModuleNotFoundError):
        spec.loader.exec_module(module)
