# Etapa 3 — Airflow no kind

**VERIFICADO** — chart oficial 1.20.0 / Airflow 3.1.8, UI local, executor, retenção e duas execuções em pods distintos com o mesmo resultado. Os JWTs que o Airflow 3.1.8 inclui no log foram redigidos.

Primeira instalação: `password authentication failed for user "airflow"`. A sondagem `psql` no pod PostgreSQL retornou `original=ok` e `trimmed=fail` para a senha com e sem a quebra final. A URI passou a codificar os mesmos bytes que o Secret usa. A primeira tentativa de upgrade, limitada externamente a 165s, saiu `124` enquanto o triggerer reiniciava; o smoke abaixo mostra o estado após o rollout.

```text
$ bash scripts/airflow-smoke.sh
$ kubectl -n airflow get pods and API Server service
NAME                                            READY   STATUS      RESTARTS        AGE
cnpj-intel-5861-api-server-7b46897864-pzwc5     1/1     Running     0               4m55s
cnpj-intel-5861-create-user-7zksm               0/1     Completed   1 (4m37s ago)   4m55s
cnpj-intel-5861-dag-processor-d5f94b897-tn4q8   2/2     Running     0               4m55s
cnpj-intel-5861-postgresql-0                    1/1     Running     0               4m54s
cnpj-intel-5861-run-airflow-migrations-gt7ln    0/1     Completed   0               4m55s
cnpj-intel-5861-scheduler-547bd57747-sncsh      2/2     Running     0               4m55s
cnpj-intel-5861-statsd-687ffdb557-kqzgt         1/1     Running     0               11m
cnpj-intel-5861-triggerer-0                     2/2     Running     0               2m24s
NAME                         TYPE       CLUSTER-IP    EXTERNAL-IP   PORT(S)          AGE
cnpj-intel-5861-api-server   NodePort   10.96.9.164   <none>        8080:30080/TCP   11m

$ curl http://127.0.0.1:18080/
HTTP 200

$ airflow config get-value core executor
KubernetesExecutor

$ airflow config get-value kubernetes_executor delete_worker_pods
False

$ airflow dags list-import-errors -o json
[]
dag_id          | is_paused
================+==========
synthetic_smoke | True     
                           

$ airflow dags trigger synthetic_smoke --run-id smoke-20261203010046-1 --conf {refs_mode:synthetic}
[{"dag_id":"synthetic_smoke","run_id":"smoke-20261203010046-1","state":"queued"}]

$ kubectl -n airflow get pod synthetic-smoke-deterministic-result-nl8gdl4c -o wide
NAME                                            READY   STATUS              RESTARTS   AGE   IP       NODE                     NOMINATED NODE   READINESS GATES
synthetic-smoke-deterministic-result-nl8gdl4c   0/1     ContainerCreating   0          0s    <none>   cnpj-intel-5861-worker   <none>           <none>
pod/synthetic-smoke-deterministic-result-nl8gdl4c condition met

$ kubectl -n airflow logs synthetic-smoke-deterministic-result-nl8gdl4c -c base (first 8 lines + return value)

2026-12-03T01:01:02.902706Z [info     ] setup plugin alembic.autogenerate.schemas [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:02.902861Z [info     ] setup plugin alembic.autogenerate.tables [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:02.902967Z [info     ] setup plugin alembic.autogenerate.types [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:02.903053Z [info     ] setup plugin alembic.autogenerate.constraints [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:02.903140Z [info     ] setup plugin alembic.autogenerate.defaults [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:02.903225Z [info     ] setup plugin alembic.autogenerate.comments [alembic.runtime.plugins] loc=plugins.py:37
{"timestamp":"2026-12-03T01:01:03.060829Z","level":"info","event":"Executing workload","workload":"ExecuteTask(token='[REDACTED_JWT]', ti=TaskInstance(id=UUID('01a2396b-19a1-7a47-ad14-546e26018496'), dag_version_id=UUID('01a23967-02bd-7c42-88a6-0428ed7b46fa'), task_id='deterministic_result', dag_id='synthetic_smoke', run_id='smoke-20261203010046-1', try_number=1, map_index=-1, pool_slots=1, queue='default', priority_weight=1, executor_config=None, parent_context_carrier={}, context_carrier={}), dag_rel_path=PurePosixPath('synthetic_smoke.py'), bundle_info=BundleInfo(name='dags-folder', version=None), log_path='dag_id=synthetic_smoke/run_id=smoke-20261203010046-1/task_id=deterministic_result/attempt=1.log', type='ExecuteTask')","logger":"__main__","filename":"execute_workload.py","lineno":56}
{"timestamp":"2026-12-03T01:01:04.941951Z","level":"info","event":"Done. Returned value was: cnpj-intel-5861-smoke-ok","logger":"airflow.task.operators.airflow.providers.standard.decorators.python._PythonDecoratedOperator","filename":"supervisor.py","lineno":1806}
DAG run smoke-20261203010046-1: success; worker=synthetic-smoke-deterministic-result-nl8gdl4c; result=cnpj-intel-5861-smoke-ok

$ airflow dags trigger synthetic_smoke --run-id smoke-20261203010046-2 --conf {refs_mode:synthetic}
[{"dag_id":"synthetic_smoke","run_id":"smoke-20261203010046-2","state":"queued"}]

$ kubectl -n airflow get pod synthetic-smoke-deterministic-result-hnv55sed -o wide
NAME                                            READY   STATUS              RESTARTS   AGE   IP       NODE                     NOMINATED NODE   READINESS GATES
synthetic-smoke-deterministic-result-hnv55sed   0/1     ContainerCreating   0          0s    <none>   cnpj-intel-5861-worker   <none>           <none>
pod/synthetic-smoke-deterministic-result-hnv55sed condition met

$ kubectl -n airflow logs synthetic-smoke-deterministic-result-hnv55sed -c base (first 8 lines + return value)

2026-12-03T01:01:26.917151Z [info     ] setup plugin alembic.autogenerate.schemas [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:26.917302Z [info     ] setup plugin alembic.autogenerate.tables [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:26.917394Z [info     ] setup plugin alembic.autogenerate.types [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:26.917465Z [info     ] setup plugin alembic.autogenerate.constraints [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:26.917530Z [info     ] setup plugin alembic.autogenerate.defaults [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:01:26.917596Z [info     ] setup plugin alembic.autogenerate.comments [alembic.runtime.plugins] loc=plugins.py:37
{"timestamp":"2026-12-03T01:01:27.060217Z","level":"info","event":"Executing workload","workload":"ExecuteTask(token='[REDACTED_JWT]', ti=TaskInstance(id=UUID('01a2396b-783a-7765-a70e-bd27b5c39d6a'), dag_version_id=UUID('01a23967-02bd-7c42-88a6-0428ed7b46fa'), task_id='deterministic_result', dag_id='synthetic_smoke', run_id='smoke-20261203010046-2', try_number=1, map_index=-1, pool_slots=1, queue='default', priority_weight=1, executor_config=None, parent_context_carrier={}, context_carrier={}), dag_rel_path=PurePosixPath('synthetic_smoke.py'), bundle_info=BundleInfo(name='dags-folder', version=None), log_path='dag_id=synthetic_smoke/run_id=smoke-20261203010046-2/task_id=deterministic_result/attempt=1.log', type='ExecuteTask')","logger":"__main__","filename":"execute_workload.py","lineno":56}
{"timestamp":"2026-12-03T01:01:27.369942Z","level":"info","event":"Done. Returned value was: cnpj-intel-5861-smoke-ok","logger":"airflow.task.operators.airflow.providers.standard.decorators.python._PythonDecoratedOperator","filename":"supervisor.py","lineno":1806}
DAG run smoke-20261203010046-2: success; worker=synthetic-smoke-deterministic-result-hnv55sed; result=cnpj-intel-5861-smoke-ok
exit=0
```
