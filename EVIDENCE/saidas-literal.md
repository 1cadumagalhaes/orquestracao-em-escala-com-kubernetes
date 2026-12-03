> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

```text
# Aula 2 (v01) — chamada dentro de scripts/kind-up.sh; última linha do kind
$ kind create cluster --name "$CLUSTER" --config "$GENERATED_CONFIG" --kubeconfig "$KUBECONFIG_FILE" --wait 5m
Thanks for using kind! 😊
```

```text
# Aula 2 (v01)
$ kubectl get nodes
NAME                            STATUS   ROLES           AGE   VERSION
cnpj-intel-5861-control-plane   Ready    control-plane   34m   v1.37.0
cnpj-intel-5861-worker          Ready    <none>          34m   v1.37.0
```

```text
# Aula 2 (v01)
$ kubectl get ns
NAME                 STATUS   AGE
airflow              Active   34m
argo                 Active   6m47s
argocd               Active   6m49s
cnpj-intel           Active   20m
default              Active   34m
keda                 Active   17m
kube-node-lease      Active   34m
kube-public          Active   34m
kube-system          Active   34m
local-path-storage   Active   34m
monitoring           Active   11m
```

```text
# Aula 2 (v01/v02) — apply único
$ bash scripts/fundamentals-up.sh
namespace/cnpj-intel created
resourcequota/cnpj-intel-budget created
limitrange/cnpj-intel-defaults created
configmap/cnpj-intel-runtime created
pod/fundamentals-normal created
pod/fundamentals-oom created
job.batch/fundamentals-job created
cronjob.batch/fundamentals-cronjob created
Fundamentals applied to kind-cnpj-intel-5861; generated secret remains local and private.
```

```text
# Aula 2 (v02) — captura histórica
$ kubectl --kubeconfig <repo-antigo>/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel get all
NAME                         READY   STATUS      RESTARTS   AGE
pod/fundamentals-job-j4gvg   0/1     Completed   0          10s
pod/fundamentals-normal      1/1     Running     0          10s
pod/fundamentals-oom         0/1     OOMKilled   0          10s

NAME                                 SCHEDULE       TIMEZONE   SUSPEND   ACTIVE   LAST SCHEDULE   AGE
cronjob.batch/fundamentals-cronjob   */15 * * * *   <none>     False     0        <none>          10s

NAME                         STATUS     COMPLETIONS   DURATION   AGE
job.batch/fundamentals-job   Complete   1/1           10s        10s
```

```text
# Aula 2 (v02)
$ kubectl -n cnpj-intel logs pod/fundamentals-normal
```

```text
# Aula 2 (v02) — log do Job avulso; captura histórica
$ kubectl --kubeconfig <repo-antigo>/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel logs job/fundamentals-job
job-complete
```

```text
# Aula 2 (v02) — depois do CronJob
$ kubectl -n cnpj-intel get jobs
NAME                            STATUS     COMPLETIONS   DURATION   AGE
fundamentals-cronjob-29937795   Complete   1/1           4s         3m2s
```

```text
# Aula 2 (v02) — Pod avulso, não Deployment
$ kubectl -n cnpj-intel describe pod fundamentals-normal | /usr/bin/grep -A6 '^    Limits:'
    Limits:
      cpu:     50m
      memory:  32Mi
    Requests:
      cpu:        10m
      memory:     16Mi
    Environment:  <none>
```

```text
# Aula 2 (v02)
$ kubectl -n cnpj-intel get configmap,secret
NAME                            DATA   AGE
configmap/cnpj-intel-runtime    1      20m
configmap/keda-signal-db-init   1      16m
configmap/kube-root-ca.crt      1      20m

NAME                         TYPE     DATA   AGE
secret/fundamentals-secret   Opaque   1      20m
secret/keda-signal-db        Opaque   1      16m
```

```text
# Aula 3 (v03) — linha literal de scripts/airflow-up.sh (NS=airflow)
$ helm upgrade --install cnpj-intel-5861 apache-airflow/airflow --version 1.22.0 --namespace "$NS" --kubeconfig "$KCFG" --kube-context "$CTX" --values "$ROOT/infra/airflow/values.yaml" --values "$ROOT/infra/airflow/git-bundle-values.yaml" --hide-notes --wait --wait-for-jobs --timeout 10m
```

```text
# Aula 3 (v03) — APP VERSION é metadado do chart
$ helm list -n airflow
NAME           	NAMESPACE	REVISION	UPDATED                                	STATUS  	CHART         	APP VERSION
cnpj-intel-5861	airflow  	2       	2026-12-02 23:51:11.337989614 -0300 -03	deployed	airflow-1.22.0	3.2.2      
```

```text
# Aula 3 (v03)
$ kubectl -n airflow get pods -l 'component in (scheduler,dag-processor,api-server)'
NAME                                             READY   STATUS    RESTARTS   AGE
cnpj-intel-5861-api-server-6c6bb6d5c4-49sh2      1/1     Running   0          34m
cnpj-intel-5861-dag-processor-6f47f8bdbd-jqwhx   2/2     Running   0          34m
cnpj-intel-5861-scheduler-7b8549584b-4mp5q       2/2     Running   0          34m
```

```text
# Aula 3 (v03)
$ kubectl -n airflow exec deploy/cnpj-intel-5861-scheduler -c scheduler -- env PYTHONWARNINGS=ignore AIRFLOW__LOGGING__LOGGING_LEVEL=ERROR airflow version
3.4.0
```

```text
# Aula 3 (v04) — captura dentro da task enquanto Running
$ kubectl -n airflow exec cnpj-market-source-archives-gjlrv2wz -c base -- env PYTHONWARNINGS=ignore AIRFLOW__LOGGING__LOGGING_LEVEL=ERROR bash -ec 'python -V; airflow version; python -c "import duckdb; print(duckdb.__version__)"'
Python 3.13.18
3.4.0
2.0.0
```

```text
# Aula 3 (v04) — saída remedida em 03/12 18:22 UTC, pós-troca para main
$ head -n 4 infra/airflow/git-bundle-values.yaml
# Overlay for local GitDagBundle from a committed bare mirror on each kind node.
config:
  dag_processor:
    dag_bundle_config_list: '[{"name":"cnpj-git","classpath":"airflow.providers.git.bundles.git.GitDagBundle","kwargs":{"tracking_ref":"main","subdir":"dags","repo_url":"file:///opt/course/dag-origin/repo.git"}}]'
```

```text
# Aula 3 (v04)
$ kubectl -n airflow logs deploy/cnpj-intel-5861-dag-processor -c dag-processor | /usr/bin/grep -m 3 -E 'DAG bundles loaded: cnpj-git|git_conn_id=None|Added new DAG bundle cnpj-git'
2026-12-03T02:45:05.817114Z [info     ] DAG bundles loaded: cnpj-git   [airflow.dag_processing.bundles.manager.DagBundlesManager] loc=manager.py:344
2026-12-03T02:45:05.825497Z [info     ] Connection not found but repo_url provided, continuing without Airflow connection [airflow.providers.git.bundles.git] bare_repo_path=PosixPath('/tmp/airflow/dag_bundles/cnpj-git/bare') bundle_name=cnpj-git git_conn_id=None loc=git.py:142 repo_path=PosixPath('/tmp/airflow/dag_bundles/cnpj-git/tracking_repo') sparse_dirs=None submodules=False version=None versions_path=PosixPath('/tmp/airflow/dag_bundles/cnpj-git/versions')
2026-12-03T02:45:05.826926Z [info     ] Added new DAG bundle cnpj-git to the database [airflow.dag_processing.bundles.manager.DagBundlesManager] loc=manager.py:418
```

```text
# Aula 3 (v04) — os oito pods mantidos após o run
$ kubectl -n airflow get pods -l run_id=cnpj-git-demo-20261203025231
NAME                                   READY   STATUS      RESTARTS   AGE
cnpj-market-build-gold-3o2hmwj3        0/1     Completed   0          24m
cnpj-market-build-mart-kwspl67w        0/1     Completed   0          24m
cnpj-market-build-silver-5v3fj8nj      0/1     Completed   0          25m
cnpj-market-build-silver-nuff7wxq      0/1     Completed   0          25m
cnpj-market-build-silver-r1rpsfrr      0/1     Completed   0          24m
cnpj-market-build-silver-sb04kp0a      0/1     Completed   0          24m
cnpj-market-build-silver-uwhcxrpd      0/1     Completed   0          25m
cnpj-market-source-archives-gjlrv2wz   0/1     Completed   0          25m
```

```text
# Aula 3 (v04)
$ kubectl -n airflow exec deploy/cnpj-intel-5861-scheduler -c scheduler -- env PYTHONWARNINGS=ignore AIRFLOW__LOGGING__LOGGING_LEVEL=ERROR airflow tasks list cnpj_market
build_gold
build_mart
build_silver
source_archives
```

```text
# Aula 3 (v04) — fila do run no metastore
$ kubectl -n airflow exec deploy/cnpj-intel-5861-scheduler -c scheduler -- env PYTHONWARNINGS=ignore AIRFLOW__LOGGING__LOGGING_LEVEL=ERROR python -c 'from airflow.models.dagrun import DagRun; from airflow.utils.session import create_session; s=create_session(); db=s.__enter__(); r=db.query(DagRun).filter_by(dag_id="cnpj_market",run_id="cnpj-git-demo-20261203025231").one(); print("queued_at="+r.queued_at.isoformat()); s.__exit__(None,None,None)'
queued_at=2026-12-03T02:52:36.089097+00:00
```

```text
# Aula 3 (v04) — timestamp da primeira linha gravada
$ kubectl -n airflow logs cnpj-market-source-archives-gjlrv2wz -c base --timestamps | /usr/bin/head -n 1 | cut -d ' ' -f 1
2026-12-03T02:52:40.451290963Z
```

```text
# Aula 3 (v04)
$ uv run --locked python -c 'from decimal import Decimal as D; print(f"queued_at → primeira linha do pod: {D("40.451290963")-D("36.089097"):.3f} s")'
queued_at → primeira linha do pod: 4.362 s
```

```text
O `src/` fica no checkout que o `GitDagBundle` clona dentro do pod, em `/tmp/airflow/dag_bundles/cnpj-git/versions/<commit>/src/`: não vem da imagem nem é um volume de fontes; o volume read-only fornece apenas o repositório Git bare.
```

Cortes: na aula 2 o `apply` é único, o Pod avulso executa `sleep 3600` (sem log e não `Completed` na captura), e não há Deployment com env de ConfigMap/Secret; na aula 3 o Git local não usa `git_conn_id`, as oito instâncias não rodam simultaneamente e os 4,362 s medem da entrada na fila do Airflow à primeira linha gravada pelo pod, não do Enter até o texto aparecer na tela.
