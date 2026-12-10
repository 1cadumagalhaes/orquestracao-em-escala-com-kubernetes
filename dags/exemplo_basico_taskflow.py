"""Same 4-task example written with TaskFlow (`@dag` + `@task`).

Deliberately paired with `exemplo_basico_classic.py`: same tasks, same output, different
authoring style. XCom is handled implicitly by passing task outputs as arguments.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import cast

from airflow.sdk import dag, task


@dag(
    dag_id="exemplo_basico_taskflow",
    description="Exemplo didático de 4 tasks no formato TaskFlow (@dag + @task).",
    start_date=datetime(2025, 1, 1, tzinfo=UTC),
    schedule=None,
    catchup=False,
    is_paused_upon_creation=True,
    tags=["exemplo", "taskflow", "comparacao"],
)
def exemplo_basico_taskflow() -> None:
    @task
    def inicio() -> None:
        print("Iniciando exemplo TaskFlow (@dag/@task)...")
        time.sleep(2)

    @task
    def gerar_lote() -> dict[str, int | str]:
        lote: dict[str, int | str] = {
            "competencia": "2026-11",
            "arquivos": 3,
            "estilo": "taskflow",
        }
        print(f"[taskflow] lote gerado: {lote}")
        return lote

    @task
    def processar_lote(lote: dict[str, int | str]) -> dict[str, int | str]:
        print(f"[taskflow] processando lote: {lote}")
        time.sleep(2)
        resultado: dict[str, int | str] = {
            "competencia": str(lote.get("competencia", "")),
            "processados": int(lote.get("arquivos", 0)),
            "estilo": "taskflow",
        }
        print(f"[taskflow] resultado: {resultado}")
        return resultado

    @task
    def resumo(resultado: dict[str, int | str]) -> None:
        print(f"[taskflow] resumo final: {resultado}")

    started = inicio()
    lote = gerar_lote()
    resultado = processar_lote(cast(dict[str, int | str], lote))
    resumo(cast(dict[str, int | str], resultado))
    started >> lote


exemplo_basico_taskflow()
