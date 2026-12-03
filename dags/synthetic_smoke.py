"""Deterministic, side-effect-free DAG used only to validate local Airflow."""

from datetime import UTC, datetime, timedelta

from airflow.sdk import DAG, Param, get_current_context, task

with DAG(
    dag_id="synthetic_smoke",
    description="Local executor smoke test; no CNPJ or external data access.",
    start_date=datetime(2024, 1, 1, tzinfo=UTC),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    dagrun_timeout=timedelta(minutes=5),
    default_args={"retries": 0, "execution_timeout": timedelta(minutes=2)},
    params={"refs_mode": Param("synthetic", const="synthetic")},
    tags=["synthetic", "smoke"],
) as dag:

    @task
    def deterministic_result() -> str:
        if get_current_context()["params"]["refs_mode"] != "synthetic":
            raise ValueError("Only synthetic references are supported by the smoke DAG")
        return "cnpj-intel-5861-smoke-ok"

    deterministic_result()
