# Handover da fleet — conferências no desktop x86_64

No checkpoint original abaixo, este checkout tinha só a infraestrutura e `dags/synthetic_smoke.py`. Na retomada, Cadu aprovou a reconstrução no desktop e restringiu o alvo a `linux/amd64`. Não foram importados fontes, histórico, imagens, `.venv/` ou `.local/` da fleet.

**Aproveitado como especificação:** o endpoint WebDAV e a leitura Latin-1 com `;`; o cuidado com `Content-Range`; a tipagem da competência ao ler Parquet; o caminho absoluto no smoke de Airflow/SQLite; e o cenário sintético como prova separada. **Descartado como evidência de entrega:** contagens de testes da fleet, seu worktree e seus artefatos, sua validação em ARM e as alegações de escala não reproduzidas aqui. A competência de 2026-01 abaixo é histórica; o inventário novo e as leituras do pipeline ficam em `EVIDENCE/pipeline.md`.

## 1. Receita — VERIFICADO: refs e headers; NÃO VERIFICADO: ZIPs grandes completos

Competência `2026-01` no WebDAV público indicado no handover. O GET de cada referência foi aberto como ZIP, o CSV foi parseado em Latin-1 com separador `;` e o número de colunas foi validado. Para os dois ZIPs maiores, `curl --range 0-0 --max-filesize 1024` impediu download acidental. **Não tratar HTTP 206 como prova de que o servidor respeitou o limite:** `Content-Range` retornou o arquivo inteiro nos dois casos.

```text
$ uv run --no-project --offline python (contar linhas CSV das refs ZIP; sem downloads grandes)
Cnaes.zip: HTTP 200; 22078 bytes; 1359 linhas de 2 colunas
Municipios.zip: HTTP 200; 43443 bytes; 5572 linhas de 2 colunas
Naturezas.zip: HTTP 200; 1563 bytes; 91 linhas de 2 colunas
exit=0

$ curl GET range 0-0 com query exclusiva (sem baixar o ZIP completo)
Empresas1.zip:
curl: (63) Maximum file size exceeded
HTTP/1.1 206 Partial Content
Content-Range: bytes 0-77861127/77861128
body_bytes=0
curl_exit=63
Estabelecimentos1.zip:
curl: (63) Maximum file size exceeded
HTTP/1.1 206 Partial Content
Content-Range: bytes 0-340741591/340741592
body_bytes=0
curl_exit=63
```

Tamanho total informado: `77.861.128 + 340.741.592 + 22.078 + 43.443 + 1.563 = 418.669.804 bytes`.

## 2. SQLite e Airflow — VERIFICADO com o smoke local

No contêiner oficial isolado, em SQLite recém-migrado, `airflow dags list` disse `No data found`. `airflow dags test synthetic_smoke -f /opt/airflow/dags/synthetic_smoke.py` passou usando o caminho absoluto. O DAG de CNPJ e as tasks mapeadas não fizeram parte da prova.

```text
$ docker run --rm --network none (Airflow 3.1.8; SQLite isolado; dags read-only)
Python 3.12.13
3.1.8
No data found
2026-12-03T01:18:26.853537Z [info     ] Done. Returned value was: cnpj-intel-5861-smoke-ok [airflow.task.operators.airflow.providers.standard.decorators.python._PythonDecoratedOperator] loc=python.py:230
2026-12-03T01:18:26.874666Z [info     ] Task instance state updated    [airflow.api_fastapi.execution_api.routes.task_instances] loc=task_instances.py:424 new_state=success rows_affected=1 ti_id=01a2397b-327d-7b51-97cf-955aa2ac07e0
2026-12-03T01:18:26.883513Z [info     ] DagRun Finished: dag_id=synthetic_smoke, logical_date=2026-12-03 01:18:24.786315+00:00, run_id=manual__2026-12-03T01:18:24.880581+00:00, run_start_date=2026-12-03 01:18:24.786315+00:00, run_end_date=2026-12-03 01:18:26.883456+00:00, run_duration=2.097141, state=success, run_type=manual, data_interval_start=2026-12-03 01:18:24.786315+00:00, data_interval_end=2026-12-03 01:18:24.786315+00:00, [airflow.models.dagrun.DagRun] loc=dagrun.py:1275
dags_test_exit=0
exit=0
```

## 3. Inferência Hive — VERIFICADO: reprodução mínima; A VALIDAR NO DESKTOP: segundo run do pipeline

Um Parquet escrito com coluna física `month VARCHAR` sob `month=202601/uf=SP/` voltou como `BIGINT` na leitura padrão. Para conservar a descoberta de partições, a alternativa demonstrada é `read_parquet(..., hive_partitioning=true, hive_types={'month': VARCHAR, 'uf': VARCHAR})`. Desativar Hive funcionou nesta prova porque ambas as colunas também estavam no arquivo. Isso **não** prova a idempotência da escrita do pipeline.

```text
$ uv run --no-project --with duckdb==1.4.4 python <prova mínima de Hive>
Downloading duckdb (19.5MiB)
 Downloaded duckdb
Installed 1 package in 41ms
DuckDB 1.4.4
default (202601, 'BIGINT', 'SP')
sem Hive ('202601', 'VARCHAR', 'SP')
Hive tipado ('202601', 'VARCHAR', 'SP')
exit=0
```

## 4. Airflow e blocos de cluster — VERIFICADO no kind local

Todos os comandos que consultam Kubernetes usaram o kubeconfig do repo e o contexto `kind-cnpj-intel-5861`. Os testes de comportamento e as validações estritas anteriores estão em `airflow.md`, `keda.md`, `observabilidade.md`, `argo.md` e `verificacoes.md`. O snapshot abaixo confirma o estado atual, não um novo deploy.

```text
$ helm list (namespace airflow, kubeconfig local)
NAME           	NAMESPACE	REVISION	UPDATED                                	STATUS  	CHART         	APP VERSION
cnpj-intel-5861	airflow  	2       	2026-12-02 22:13:21.913994157 -0300 -03	deployed	airflow-1.20.0	3.1.8      

$ kubectl -n airflow get pods -l kubernetes_executor=True
NAME                                            READY   STATUS      RESTARTS   AGE
synthetic-smoke-deterministic-result-f4llte1x   0/1     Completed   0          8m49s
synthetic-smoke-deterministic-result-o12snobh   0/1     Completed   0          7m47s

$ kubectl ... exec ... airflow config get-value kubernetes_executor delete_worker_pods
False

$ kubectl -n cnpj-intel get scaledobject
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE   FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     True    False    False      Unknown   postgresql   keda-signal-db-auth   7m30s

$ kubectl -n observability get deploy
NAME         READY   UP-TO-DATE   AVAILABLE   AGE
grafana      1/1     1            1           9m12s
prometheus   1/1     1            1           9m12s

$ kubectl -n argocd get deploy argocd-server
NAME            READY   UP-TO-DATE   AVAILABLE   AGE
argocd-server   1/1     1            1           8m53s

$ kubectl -n argo get deploy workflow-controller
NAME                  READY   UP-TO-DATE   AVAILABLE   AGE
workflow-controller   1/1     1            1           8m47s

$ curl localhost Airflow UI
HTTP 200

$ kubectl -n airflow get pods -l kubernetes_executor=True (recursos base)
synthetic-smoke-deterministic-result-f4llte1x	250m/512Mi/1536Mi
synthetic-smoke-deterministic-result-o12snobh	250m/512Mi/1536Mi

$ kubectl -n airflow get sts <postgres> (nomes de chaves e Secrets, sem valores)
POSTGRES_PASSWORD	airflow-postgresql-auth	password
POSTGRES_POSTGRES_PASSWORD	airflow-postgresql-auth	postgres-password

$ kubectl -n airflow get deploy <scheduler> (nome de Secret do metastore, sem valores)
AIRFLOW__DATABASE__SQL_ALCHEMY_CONN	airflow-metadata	connection

$ git check-ignore .venv/bin/python .local/airflow/secrets/admin-password
.venv/bin/python
.local/airflow/secrets/admin-password
exit=0
```

## 5. Itens pendentes no checkpoint original (histórico)

- Executar `uv run pytest -q` no pacote do pipeline; esperado: suíte verde, incluindo a leitura de `month` como `VARCHAR` e o teste de abertura/encerramento. As contagens `24/1` são da fleet, não daqui.
- Rodar a mesma competência sintética duas vezes; esperado: mesmas chaves, contagens, conteúdo lógico de silver/gold/mart e sem partições duplicadas. A fixture e o comando de pipeline ainda não existem no checkout desktop.
- Rodar o DAG mapeado com SQLite migrado e `airflow dags test <dag> -f <caminho absoluto>`; esperado: SP/RJ/MG bem-sucedidos. Depois repetir no executor Kubernetes com `refs_mode=synthetic`.
- Build das imagens da aula e mount de dados no pod: não exercitados porque o checkout não contém Dockerfile, wheel nem o workload de dados. O smoke atual monta os **DAGs**, não `/cnpj-data`.
- Capturas de tela do roteiro de gravação: **NÃO VERIFICADO** neste handover; as evidências registradas aqui são saídas de comandos.
