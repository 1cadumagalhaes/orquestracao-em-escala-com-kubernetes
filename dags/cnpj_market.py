"""Airflow 3 DAG for the cached demo or complete Receita CNPJ market pipeline."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from airflow.sdk import DAG, Param, get_current_context, task
from kubernetes.client import models as k8s

ROOT = Path("/cnpj-data")
IMAGE = "cnpj-intel-airflow:3.1.8"
WORKER = "cnpj-intel-5861-worker"
REFS = {"Cnaes.zip", "Municipios.zip", "Naturezas.zip"}


def load_pipeline_module():
    import importlib
    import sys

    source = Path(__file__).resolve().parent.parent / "src"
    sys.path.insert(0, str(source))
    module = importlib.import_module("cnpj_intel")
    expected = source / "cnpj_intel" / "__init__.py"
    if Path(module.__file__).resolve() != expected:
        raise RuntimeError(f"cnpj_intel imported from unexpected path: {module.__file__}")
    return module


def pod_override() -> k8s.V1Pod:
    return k8s.V1Pod(
        spec=k8s.V1PodSpec(
            node_selector={"kubernetes.io/hostname": WORKER},
            containers=[
                k8s.V1Container(
                    name="base",
                    image=IMAGE,
                    image_pull_policy="Never",
                    resources=k8s.V1ResourceRequirements(
                        requests={"cpu": "500m", "memory": "1Gi"},
                        limits={"cpu": "2", "memory": "4Gi"},
                    ),
                    volume_mounts=[k8s.V1VolumeMount(name="cnpj-data", mount_path="/cnpj-data")],
                )
            ],
            volumes=[
                k8s.V1Volume(
                    name="cnpj-data",
                    host_path=k8s.V1HostPathVolumeSource(
                        path="/opt/course/cnpj-data", type="Directory"
                    ),
                )
            ],
        )
    )


with DAG(
    dag_id="cnpj_market",
    description="Cached demo or full Receita Federal CNPJ pipeline, mapped on KubernetesExecutor.",
    start_date=datetime(2024, 1, 1, tzinfo=UTC),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    max_active_tasks=4,
    dagrun_timeout=timedelta(days=3),
    default_args={"retries": 0, "execution_timeout": timedelta(hours=24)},
    params={
        "month": Param("2026-11", type="string", pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
        "mode": Param("demo", enum=["demo", "full"]),
    },
    tags=["cnpj", "market", "kubernetes"],
) as dag:

    @task(executor_config={"pod_override": pod_override()})
    def source_archives() -> list[dict[str, str]]:
        load_pipeline_module()
        from cnpj_intel.pipeline import COMPANIES, ESTABS, KNOWN, REFS, discover, validate_month

        params = get_current_context()["params"]
        month = validate_month(str(params["month"]))
        mode = str(params["mode"])
        root = ROOT / mode
        names = discover(root, month, offline=mode == "demo")
        if mode == "full" and set(names) != set(KNOWN):
            missing = sorted(set(KNOWN) - set(names))
            raise ValueError(
                f"Full source inventory is not 23 archives; missing_count={len(missing)}"
            )
        if mode == "demo":
            companies = [n for n in names if n in COMPANIES]
            establishments = [n for n in names if n in ESTABS]
            if len(companies) != 1 or len(establishments) != 1 or not set(REFS).issubset(names):
                raise ValueError(
                    "Demo cache must contain one Empresas, one Estabelecimentos, and 3 refs"
                )
            names = sorted([*companies, *establishments, *REFS])
        return [{"name": name, "month": month, "mode": mode} for name in names]

    @task(executor_config={"pod_override": pod_override()}, max_active_tis_per_dag=1)
    def build_silver(source: dict[str, str]) -> dict[str, int | float | str]:
        load_pipeline_module()
        from cnpj_intel.pipeline import process_file

        return process_file(
            ROOT / source["mode"], source["month"], source["name"], offline=source["mode"] == "demo"
        )

    @task(executor_config={"pod_override": pod_override()})
    def build_gold(sources: list[dict[str, str]]) -> dict[str, int | float | str]:
        load_pipeline_module()
        from cnpj_intel.pipeline import gold

        first = sources[0]
        return gold(ROOT / first["mode"], first["month"])

    @task(executor_config={"pod_override": pod_override()})
    def build_mart(
        sources: list[dict[str, str]], _gold_result: dict[str, int | float | str]
    ) -> dict[str, int | float | str]:
        load_pipeline_module()
        from cnpj_intel.pipeline import mart

        first = sources[0]
        return mart(ROOT / first["mode"], first["month"])

    sources = source_archives()
    silver = build_silver.expand(source=sources)
    gold_result = build_gold(sources)
    silver >> gold_result
    build_mart(sources, gold_result)
