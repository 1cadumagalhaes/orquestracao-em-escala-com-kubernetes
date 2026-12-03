# Testes, lint e tipos — Airflow 3.4.0

## Suíte e verificadores — VERIFICADO

`ty` analisa `src/` e `tests/` no ambiente leve; os imports reais de Airflow, bundle e task mapeada são exercitados no runtime oficial.

```text
$ uv run --locked pytest -q
.............                                                            [100%]
13 passed in 0.86s
$ uv run --locked pytest -q tests/test_dag_contract.py -v
tests/test_dag_contract.py ..                                            [100%]
2 passed in 0.01s
$ uv run --locked ruff check .
All checks passed!
$ uv run --locked ruff format --check .
32 files already formatted
$ uv run --locked ty check src tests
All checks passed!
$ uv lock --check
Resolved 10 packages in 0.54ms
$ make check
uv run ruff check .
All checks passed!
uv run --locked ty check src tests
All checks passed!
uv run pytest -q
.............                                                            [100%]
13 passed in 0.95s
exit=0
```

## O contrato da DAG é testado, não presumido

`tests/test_dag_contract.py` lê `dags/cnpj_market.py` como AST, sem importar Airflow: recusa dependência de pipeline no nível de módulo e fixa o grafo de tasks. O teste tem de ser capaz de falhar; a mutação abaixo insere `import duckdb` no topo de uma cópia e a asserção quebra.

```text
$ mutation check (cópia do DAG com `import duckdb` no nível de módulo)
mutation detected: module-level imports would break parsing in the Airflow core image: ['duckdb']; move them inside the task body
```

## DAG com dado real pequeno — VERIFICADO no kind, não em pytest

A prova com dado real é o run `cnpj-git-demo-20261203025231`: 384 estabelecimentos reais de `2026-11` (128 por UF em MG/RJ/SP), 8 pods `Succeeded`, `gold rows=384 unmatched=0` e `mart rows=310`. O log das tasks lê o bundle `cnpj-git` e o `cnpj_intel` do checkout versionado. Saída completa em [airflow-cnpj.md](airflow-cnpj.md) e o frame em [airflow-cnpj-run-verde.png](airflow-cnpj-run-verde.png).

O mês completo, 26 pods, está em [escala-3.4.0.md](escala-3.4.0.md), com a errata de leitura em [escala-3.4.0-errata.md](escala-3.4.0-errata.md).

## O que não é teste

Não há teste que inicialize um scheduler ou um pod: isso exige cluster e fica nas provas de integração acima. A suíte local cobre extração, tipagem, determinismo em duas execuções, conflito de empresa, mart e validação de nomes com fixtures próprias.
