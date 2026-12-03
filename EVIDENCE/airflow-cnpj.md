# Airflow CNPJ no kind (linux/amd64)

## Acesso ao Airflow existente — VERIFICADO

```text
$ kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow port-forward svc/cnpj-intel-5861-api-server 8080:8080
Forwarding from 127.0.0.1:8080 -> 8080
Forwarding from [::1]:8080 -> 8080
$ curl -fsS --max-time 5 -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:8080/
HTTP 200
exit=0
```

## DAG CNPJ mapeado — NÃO VERIFICADO

Ainda não há execução do DAG CNPJ neste cluster. O smoke sintético da infraestrutura não conta como execução do pipeline, e o HTTP acima é apenas prova de acesso à UI.

## 1.1–1.2 Inventário real do Airflow 3.1.8 e escolha do bundle

```bash
kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow exec -i deploy/cnpj-intel-5861-dag-processor -c dag-processor -- bash -s <<'SH'
set -euo pipefail
export AIRFLOW__LOGGING__LOGGING_LEVEL=ERROR
export PYTHONWARNINGS=ignore
printf '$ airflow version\n'; airflow version
printf '$ python -c <bundle inventory>\n'
python -c 'import inspect, importlib, pkgutil; import airflow.dag_processing.bundles as b; from airflow.dag_processing.bundles.base import BaseDagBundle; modules=[m.name for m in pkgutil.iter_modules(b.__path__, b.__name__ + ".")]; print("modules:", modules); print("classes:", [f"{obj.__module__}.{name} (abstract={inspect.isabstract(obj)})" for m in modules for name,obj in inspect.getmembers(importlib.import_module(m),inspect.isclass) if obj.__module__ == m and issubclass(obj,BaseDagBundle)]); from airflow.dag_processing.bundles.local import LocalDagBundle; print("LocalDagBundle signature:", inspect.signature(LocalDagBundle)); print("GitDagBundle:", end=" "); exec("try:\n from airflow.providers.git.bundles.git import GitDagBundle; print(GitDagBundle.__module__)\nexcept ModuleNotFoundError as e: print(e)")'
printf '$ airflow config get-value dag_processor dag_bundle_config_list\n'; airflow config get-value dag_processor dag_bundle_config_list
SH
```

```text
$ airflow version
3.1.8
$ python -c <bundle inventory>
modules: ['airflow.dag_processing.bundles.base', 'airflow.dag_processing.bundles.local', 'airflow.dag_processing.bundles.manager']
classes: ['airflow.dag_processing.bundles.base.BaseDagBundle (abstract=True)', 'airflow.dag_processing.bundles.local.LocalDagBundle (abstract=False)']
LocalDagBundle signature: (*, path: 'str | None' = None, **kwargs) -> 'None'
GitDagBundle: airflow.providers.git.bundles.git
$ airflow config get-value dag_processor dag_bundle_config_list
[{"classpath":"airflow.dag_processing.bundles.local.LocalDagBundle","kwargs":{},"name":"dags-folder"}]
```

```text
$ defaults (lines containing dag_bundle_config_list)
2159:# Example: dag_bundle_config_list = [
2160-#       {
2161-#         "name": "my-git-repo",
2162-#         "classpath": "airflow.providers.git.bundles.git.GitDagBundle",
2163-#         "kwargs": {
2164-#           "subdir": "dags",
2165-#           "tracking_ref": "main",
2166-#           "refresh_interval": 0
2167-#         }
--
2173:# dag_bundle_config_list = [
2174-#       {
2175-#         "name": "dags-folder",
2176-#         "classpath": "airflow.dag_processing.bundles.local.LocalDagBundle",
2177-#         "kwargs": {}
2178-#       }
2179-#     ]
2180-
2181-# How often (in seconds) to refresh, or look for new files, in a DAG bundle.

$ airflow config get-value core executor
KubernetesExecutor

$ airflow config get-value core dags_folder
/opt/airflow/dags
/opt/airflow/dags
exit=0
```

Endpoints da API pública checados no pacote instalado do api-server com `python -c`, listando submódulos e rotas do objeto FastAPI nos módulos de DAG e código fonte:

```text
public modules with bundle/upload: []
airflow.api_fastapi.core_api.routes.public.dags [(['GET'], '/dags'), (['GET'], '/dags/{dag_id}'), (['GET'], '/dags/{dag_id}/details'), (['PATCH'], '/dags/{dag_id}'), (['PATCH'], '/dags'), (['POST'], '/dags/{dag_id}/favorite'), (['POST'], '/dags/{dag_id}/unfavorite'), (['DELETE'], '/dags/{dag_id}')]
airflow.api_fastapi.core_api.routes.public.dag_sources [(['GET'], '/dagSources/{dag_id}')]
```

Não há upload/armazenamento gerenciado de bundles exposto nesse inventário. `GitDagBundle` existe no provider instalado, mas precisa de um repositório Git com o estado versionado; não é o caminho desta entrega sem commit/publicação. A aula usa `airflow.dag_processing.bundles.local.LocalDagBundle`, nome `dags-folder`. No smoke inicial, `kwargs={}` resolve a pasta via `[core] dags_folder=/opt/airflow/dags`; a configuração alvo torna o caminho explícito com `kwargs={"path":"/opt/airflow/dags"}`. Sem git-sync, PVC de DAG ou DAG embutido na imagem.

## 1.3–1.4 Bundle no pod do Executor — VERIFICADO com smoke de caminho

O hostPath precisa existir **também no pod da task**, não só no processador. O kind monta `<repo>/dags` como `/opt/course/dags` no nó; o template do executor monta esse hostPath no contêiner, como `/opt/airflow/dags` somente leitura. Abaixo, seleção do watch e do log do pod (só os campos de evento das linhas JSON, sem JWT):

```text
$ airflow dags trigger synthetic_smoke --run-id bundle-native-20261203021631 --conf {refs_mode:synthetic} -o json
[{"dag_id":"synthetic_smoke","run_id":"bundle-native-20261203021631","state":"queued"}]
$ kubectl -n airflow get pods -l dag_id=synthetic_smoke,run_id=bundle-native-20261203021631,kubernetes_executor=True -w
pod/synthetic-smoke-deterministic-result-sx2d3yfg condition met
synthetic-smoke-deterministic-result-sx2d3yfg   0/1   Pending   0     0s
synthetic-smoke-deterministic-result-sx2d3yfg   0/1   Pending   0     0s
synthetic-smoke-deterministic-result-sx2d3yfg   0/1   ContainerCreating   0     0s
synthetic-smoke-deterministic-result-sx2d3yfg   0/1   ContainerCreating   0     1s
synthetic-smoke-deterministic-result-sx2d3yfg   1/1   Running             0     1s
synthetic-smoke-deterministic-result-sx2d3yfg   0/1   Completed           0     14s
synthetic-smoke-deterministic-result-sx2d3yfg   0/1   Completed           0     15s
$ kubectl -n airflow get pod synthetic-smoke-deterministic-result-sx2d3yfg -o json (selected mount, path and phase)
{"node":"cnpj-intel-5861-worker","phase":"Succeeded","dagMount":[{"mountPath":"/opt/airflow/dags","name":"course-dags","readOnly":true}],"dagVolume":[{"hostPath":{"path":"/opt/course/dags","type":"Directory"},"name":"course-dags"}]}
$ kubectl -n airflow logs synthetic-smoke-deterministic-result-sx2d3yfg -c base (selected lines, task pod)
{"event":"DAG bundles loaded: dags-folder"}
{"event":"Filling up the DagBag from /opt/airflow/dags/synthetic_smoke.py"}
{"event":"Done. Returned value was: cnpj-intel-5861-smoke-ok"}
$ airflow dags list-runs synthetic_smoke -o json (seleção)
bundle-native-20261203021631 state=success
exit=0
```

O smoke prova o caminho de execução, não o DAG de negócio CNPJ. **1.5 — NÃO VERIFICADO:** não repeti `down.sh && up.sh` com o novo DAG de CNPJ; o ciclo histórico anterior não é essa prova.

## Par original `Empresas0` + `Estabelecimentos0` — VERIFICADO, não é uma amostra relacional completa

Gold isolado com os Parquets de prata desse par e as três referências do mesmo mês, sem alterar a execução integral.

```text
$ uv run --locked cnpj-intel --root .local/receita/demo-pair-0 --month 2026-11 --offline gold
gold: file=.local/receita/demo-pair-0/gold/month=2026-11/establishments.parquet rows=31592502 seconds=83.773 unmatched=17162185 conflicts=0
ExecMainStatus=0
```

A prata `Empresas0` contém 30.614.846 registros. O par 0 **não** é fechado sobre `cnpj_basico`: ficaram 17.162.185 estabelecimentos sem empresa. Outros pares não foram medidos até o fechamento.

## Implementação do DAG CNPJ — código presente; execução NÃO VERIFICADA

`dags/cnpj_market.py` mapeia a silver por ZIP; `Dockerfile` não inclui DAGs. `infra/airflow/values.yaml` mantém o hostPath de DAGs como fonte do LocalDagBundle e o mount de dados é somente no `pod_override()` das tasks CNPJ: `/opt/course/cnpj-data` no nó `cnpj-intel-5861-worker` → `/cnpj-data` no pod. Não é MinIO nem PVC de DAG. `scripts/airflow-cnpj-up.sh` carrega a imagem local e aplica o chart, mas ainda não rodou.

```text
$ KUBECONFIG="$PWD/.local/kind/kubeconfig" kind get nodes --name cnpj-intel-5861
cnpj-intel-5861-worker
cnpj-intel-5861-control-plane
$ docker exec cnpj-intel-5861-worker test -d /opt/course/cnpj-data
exit=1
```

O modo `demo` existe no DAG como contrato de execução (um ZIP de cada entidade e três referências); falta alimentar o diretório no nó e provar uma execução real com um recorte coerente. Nenhum build, aplicação Helm ou novo run CNPJ ocorreu no fechamento.

## Etapa A — mudança para GitDagBundle: BLOQUEADA / NÃO VERIFICADA

A decisão mais recente substitui o bundle local com arquivos soltos. O smoke histórico acima não prova Git. Nesta etapa não houve Helm upgrade, build, commit nem push.

```text
/home/cadu/work/alura/5861-cnpj-intel
2026-12-03T02:26:40Z
$ git rev-parse --verify HEAD
fatal: Needed a single revision
exit=128
$ git ls-remote --exit-code file:///home/cadu/work/alura/5861-cnpj-intel/.git HEAD refs/heads/master refs/heads/main
exit=2
```

No Airflow 3.1.8 instalado no dag-processor, importação e `inspect.signature(GitDagBundle)` retornaram:

```text
airflow.providers.git.bundles.git.GitDagBundle (*, tracking_ref: 'str', subdir: 'str | None' = None, git_conn_id: 'str | None' = None, repo_url: 'str | None' = None, submodules: 'bool' = False, prune_dotgit_folder: 'bool' = True, **kwargs) -> 'None'
```

A implementação instalada busca `refs/heads/*` no método `refresh()` e reseta o checkout para a ref selecionada. O acesso `file://` ao Git principal não encontrou HEAD ou ramo; os arquivos não commitados do checkout não são uma fonte de bundle. Não há falha de autenticação ou transporte demonstrada.

**Próximo passo permitido:** receber uma ref local já commitada com os DAGs ou autorização explícita para um snapshot em um repositório descartável gitignored em `.local/`, sem commit no Git principal. Configuração pretendida, ainda sem execução: `airflow.providers.git.bundles.git.GitDagBundle` com `repo_url=file:///opt/course/dag-origin/repo.git`, `tracking_ref=main`, `subdir=dags`. O hostPath proposto expõe somente a origem Git aos pods; não é o diretório de execução do DAG. A procedência do `src/` e o caminho `__file__` da task ainda não foram verificados. A etapa B aguarda a prova A.



