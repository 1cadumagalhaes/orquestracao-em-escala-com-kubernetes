"""Simple 4-task example written in the classic style (`with DAG(...)` + operators).

Deliberately paired with `exemplo_basico_taskflow.py`: same tasks, same output, different
authoring style. Here XCom is pulled by hand with `ti.xcom_pull(...)`.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.python import PythonOperator
from airflow.sdk import DAG


def _gerar_lote() -> dict[str, int | str]:
    lote: dict[str, int | str] = {"competencia": "2026-11", "arquivos": 3, "estilo": "classic"}
    print(f"[classic] lote gerado: {lote}")
    return lote


def _processar_lote(**context: Any) -> dict[str, int | str]:
    lote = context["ti"].xcom_pull(task_ids="gerar_lote") or {}
    print(f"[classic] processando lote: {lote}")
    time.sleep(2)
    resultado: dict[str, int | str] = {
        "competencia": str(lote.get("competencia", "")),
        "processados": int(lote.get("arquivos", 0)),
        "estilo": "classic",
    }
    print(f"[classic] resultado: {resultado}")
    return resultado


def _exibir_resumo(**context: Any) -> None:
    resultado = context["ti"].xcom_pull(task_ids="processar_lote") or {}
    print(f"[classic] resumo final: {resultado}")


with DAG(
    dag_id="exemplo_basico_classic",
    description="Exemplo didático de 4 tasks no formato clássico (sem TaskFlow).",
    start_date=datetime(2025, 1, 1, tzinfo=UTC),
    schedule=None,
    catchup=False,
    is_paused_upon_creation=True,
    tags=["exemplo", "classic", "comparacao"],
) as dag:
    inicio = BashOperator(
        task_id="inicio",
        bash_command='echo "Iniciando exemplo clássico (sem TaskFlow)..." && sleep 2',
    )
    gerar_lote = PythonOperator(task_id="gerar_lote", python_callable=_gerar_lote)
    processar_lote = PythonOperator(task_id="processar_lote", python_callable=_processar_lote)
    resumo = PythonOperator(task_id="resumo", python_callable=_exibir_resumo)

    inicio >> gerar_lote >> processar_lote >> resumo
