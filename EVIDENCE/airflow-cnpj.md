# Airflow CNPJ no kind (linux/amd64)

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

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
<repo-antigo>
2026-12-03T02:26:40Z
$ git rev-parse --verify HEAD
fatal: Needed a single revision
exit=128
$ git ls-remote --exit-code file://<repo-antigo>/.git HEAD refs/heads/main
exit=2
```

medido antes da troca para main (03/12) — histórico. O comando medido listava `refs/heads/master refs/heads/main`; o bare do curso hoje só tem `main`, então a ref usada é `refs/heads/main`.

No Airflow 3.1.8 instalado no dag-processor, importação e `inspect.signature(GitDagBundle)` retornaram:

```text
airflow.providers.git.bundles.git.GitDagBundle (*, tracking_ref: 'str', subdir: 'str | None' = None, git_conn_id: 'str | None' = None, repo_url: 'str | None' = None, submodules: 'bool' = False, prune_dotgit_folder: 'bool' = True, **kwargs) -> 'None'
```

A implementação instalada busca `refs/heads/*` no método `refresh()` e reseta o checkout para a ref selecionada. O acesso `file://` ao Git principal não encontrou HEAD ou ramo; os arquivos não commitados do checkout não são uma fonte de bundle. Não há falha de autenticação ou transporte demonstrada.

**Próximo passo permitido:** receber uma ref local já commitada com os DAGs ou autorização explícita para um snapshot em um repositório descartável gitignored em `.local/`, sem commit no Git principal. Configuração pretendida, ainda sem execução: `airflow.providers.git.bundles.git.GitDagBundle` com `repo_url=file:///opt/course/dag-origin/repo.git`, `tracking_ref=main`, `subdir=dags`. O hostPath proposto expõe somente a origem Git aos pods; não é o diretório de execução do DAG. A procedência do `src/` e o caminho `__file__` da task ainda não foram verificados. A etapa B aguarda a prova A.

## Etapa A — GitDagBundle em Airflow 3.4.0: VERIFICADO

O novo alvo está descrito em [decisoes.md](decisoes.md); o [cold boot](airflow-3.4.0.md) recriou o cluster antes desta prova. O snapshot do bundle é o commit local `bd0657b7e7d00344eadced8ba2c9329ec2417480`.

```text
$ airflow dags list -o json (git_bundle_smoke only)
{"dag_id":"git_bundle_smoke","fileloc":"/tmp/airflow/dag_bundles/cnpj-git/tracking_repo/dags/git_bundle_smoke.py","owners":["airflow"],"is_paused":"True","bundle_name":"cnpj-git","bundle_version":"bd0657b7e7d00344eadced8ba2c9329ec2417480"}
# medido em 03/12 18:22 UTC (config vigente, pós-troca para main)
$ airflow config get-value dag_processor dag_bundle_config_list
[{"name":"cnpj-git","classpath":"airflow.providers.git.bundles.git.GitDagBundle","kwargs":{"tracking_ref":"main","subdir":"dags","repo_url":"file:///opt/course/dag-origin/repo.git"}}]
$ airflow config get-value core executor
KubernetesExecutor
$ airflow dags unpause git_bundle_smoke
dag_id           | is_paused
=================+==========
git_bundle_smoke | True
$ airflow dags trigger git_bundle_smoke --run-id git-bundle-smoke-20261203024655 -o json
[{"dag_id":"git_bundle_smoke","run_id":"git-bundle-smoke-20261203024655","state":"queued"}]
$ kubectl -n airflow get pods -l dag_id=git_bundle_smoke,run_id=git-bundle-smoke-20261203024655,kubernetes_executor=True -w
pod/git-bundle-smoke-verify-source-k2jegxqi condition met
git-bundle-smoke-verify-source-k2jegxqi   0/1   Pending   0     0s
git-bundle-smoke-verify-source-k2jegxqi   0/1   Pending   0     0s
git-bundle-smoke-verify-source-k2jegxqi   0/1   ContainerCreating   0     0s
git-bundle-smoke-verify-source-k2jegxqi   0/1   ContainerCreating   0     1s
git-bundle-smoke-verify-source-k2jegxqi   1/1   Running             0     1s
git-bundle-smoke-verify-source-k2jegxqi   0/1   Completed           0     9s
git-bundle-smoke-verify-source-k2jegxqi   0/1   Completed           0     11s
$ kubectl -n airflow get pod git-bundle-smoke-verify-source-k2jegxqi -o json (selected volumes and mounts)
{"pod":"git-bundle-smoke-verify-source-k2jegxqi","node":"cnpj-intel-5861-worker","phase":"Succeeded","hosts":[{"name":"dag-origin","path":"/opt/course/dag-origin/repo.git"}],"mounts":[{"name":"dag-origin","mountPath":"/opt/course/dag-origin/repo.git","readOnly":true}]}

$ kubectl -n airflow logs git-bundle-smoke-verify-source-k2jegxqi -c base (seleção de eventos)
DAG bundles loaded: cnpj-git
Filling up the DagBag from /tmp/airflow/dag_bundles/cnpj-git/versions/bd0657b7e7d00344eadced8ba2c9329ec2417480/dags/git_bundle_smoke.py
{'dag_file': '/tmp/airflow/dag_bundles/cnpj-git/versions/bd0657b7e7d00344eadced8ba2c9329ec2417480/dags/git_bundle_smoke.py', 'module_file': '/tmp/airflow/dag_bundles/cnpj-git/versions/bd0657b7e7d00344eadced8ba2c9329ec2417480/src/cnpj_intel/__init__.py', 'python_version': '3.13.18 (main, Nov  3 2026, 14:39:54) [GCC 14.2.0]'}
Done. Returned value was: {'dag_file': '/tmp/airflow/dag_bundles/cnpj-git/versions/bd0657b7e7d00344eadced8ba2c9329ec2417480/dags/git_bundle_smoke.py', 'module_file': '/tmp/airflow/dag_bundles/cnpj-git/versions/bd0657b7e7d00344eadced8ba2c9329ec2417480/src/cnpj_intel/__init__.py', 'python_version': '3.13.18 (main, Nov  3 2026, 14:39:54) [GCC 14.2.0]'}
$ airflow dags list-runs git_bundle_smoke -o json (selected run)
{"dag_id":"git_bundle_smoke","run_id":"git-bundle-smoke-20261203024655","state":"success"}
exit=0

$ kubectl -n airflow port-forward svc/cnpj-intel-5861-api-server 8080:8080
Forwarding from 127.0.0.1:8080 -> 8080
Forwarding from [::1]:8080 -> 8080
$ curl http://127.0.0.1:8080/
HTTP 200
```

O pod `git-bundle-smoke-verify-source-k2jegxqi` usou a imagem `apache/airflow:3.4.0`. O bundle faz clone do **snapshot inteiro**: `subdir=dags` delimita a descoberta de DAGs, não elimina `src/`. A task adicionou `src/` ao caminho de importação e conferiu o `__file__`; não importou site-packages. O único hostPath do pod smoke era o bare read-only, não os fontes soltos.

## Etapa B — CNPJ no kind, Airflow 3.4.0: VERIFICADO para o recorte real

O par original 0, sem recorte, não é fechado. Para o modo `demo` do run abaixo, usei a prata real de novembro para selecionar chaves existentes em ambas as entidades, sem conflitos, 128 estabelecimentos ativos por UF (MG/RJ/SP). Foram reconstituídos dois ZIPs com o layout CSV da Receita, **somente com campos analíticos**; nomes e contatos não utilizados saíram vazios. As três referências continuam os ZIPs originais. Não é uma amostra sintética e não é um mês inteiro no kind.

```bash
uv run --locked python - <<'PY'
import collections
import csv
import io
import shutil
import zipfile
from pathlib import Path

import duckdb
from cnpj_intel.pipeline import SCHEMAS

root = Path('.local/receita')
month = '2026-11'
output = root / 'git-bundle-demo-34' / 'raw' / month
output.mkdir(parents=True, exist_ok=False)
with duckdb.connect() as db:
    db.execute("SET memory_limit='2GB'")
    db.execute('SET threads=2')
    db.execute("""CREATE TEMP TABLE demo_estabs AS
    WITH candidates AS (
        SELECT * FROM read_parquet('.local/receita/silver/2026-11/Estabelecimentos0.parquet')
        WHERE uf IN ('SP','RJ','MG') AND situacao_cadastral='02'
        LIMIT 75000
    ), candidate_keys AS (SELECT DISTINCT cnpj_basico FROM candidates),
    eligible AS (
        SELECT c.cnpj_basico
        FROM read_parquet('.local/receita/silver/2026-11/Empresas0.parquet') c
        SEMI JOIN candidate_keys k USING (cnpj_basico)
        GROUP BY c.cnpj_basico HAVING count(*) = 1
    )
    SELECT cnpj_basico, cnpj_ordem, cnpj_dv, identificador_matriz_filial, situacao_cadastral,
           strftime(data_inicio_atividade, '%Y%m%d') AS data_inicio_atividade,
           cnae_fiscal_principal, uf, municipio_codigo
    FROM candidates SEMI JOIN eligible USING (cnpj_basico)
    QUALIFY row_number() OVER (PARTITION BY uf ORDER BY cnpj_basico,cnpj_ordem,cnpj_dv) <= 128
    ORDER BY uf, cnpj_basico, cnpj_ordem, cnpj_dv""")
    est = db.execute('SELECT * FROM demo_estabs')
    est_cols = [column[0] for column in est.description]
    est_rows = [dict(zip(est_cols, row, strict=True)) for row in est.fetchall()]
    company = db.execute("""SELECT cnpj_basico,natureza_juridica_codigo,porte_empresa_codigo
      FROM read_parquet('.local/receita/silver/2026-11/Empresas0.parquet')
      SEMI JOIN (SELECT DISTINCT cnpj_basico FROM demo_estabs) e USING (cnpj_basico)
      ORDER BY cnpj_basico""")
    company_cols = [column[0] for column in company.description]
    company_rows = [dict(zip(company_cols, row, strict=True)) for row in company.fetchall()]

uf_counts = collections.Counter(row['uf'] for row in est_rows)
assert uf_counts == {'SP':128,'RJ':128,'MG':128}, uf_counts
unmatched = {row['cnpj_basico'] for row in est_rows} - {row['cnpj_basico'] for row in company_rows}
assert not unmatched
for name, rows in [('Empresas0.zip', company_rows), ('Estabelecimentos0.zip', est_rows)]:
    text = io.StringIO(newline='')
    writer = csv.writer(text, delimiter=';', quoting=csv.QUOTE_ALL, lineterminator='\n')
    writer.writerows([row.get(field) for field in SCHEMAS[name]] for row in rows)
    with zipfile.ZipFile(output / name, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('dados.csv', text.getvalue().encode('latin-1'))
    print(f'{name} rows={len(rows)} bytes={(output / name).stat().st_size}')
for name in ('Cnaes.zip','Municipios.zip','Naturezas.zip'):
    shutil.copyfile(root / 'raw' / month / name, output / name)
print(f'by_uf={dict(sorted(uf_counts.items()))} unmatched_company_keys={len(unmatched)}')
PY
```

```text
Empresas0.zip rows=373 bytes=2212
Estabelecimentos0.zip rows=384 bytes=6647
by_uf={'MG': 128, 'RJ': 128, 'SP': 128} unmatched_company_keys=0
exit=0
```

A entrada e a saída usam o mesmo hostPath local: `/opt/course/cnpj-data` no nó worker → `/cnpj-data` nos pods CNPJ. O bare Git é um mount separado e read-only. O disparo inicial do wrapper local falhou na cotação de `trap` antes de chamar o build; a invocação seguinte executou a tarefa sem wrapper de trap.

```text
$ docker exec cnpj-intel-5861-worker install -d -o 50000 -g 0 -m 0750 /opt/course/cnpj-data
$ docker cp .local/receita/git-bundle-demo-34 cnpj-intel-5861-worker:/opt/course/cnpj-data/demo
$ docker exec cnpj-intel-5861-worker find /opt/course/cnpj-data/demo/raw -name *.zip (nomes)
Cnaes.zip
Empresas0.zip
Estabelecimentos0.zip
Municipios.zip
Naturezas.zip
$ systemd-run --user --unit=cnpj34-image-v2 --remain-after-exit ... /usr/bin/bash scripts/airflow-cnpj-up.sh
$ systemctl --user show cnpj34-image-v2 -p Result -p ExecMainStatus
Result=success
ExecMainStatus=0
$ docker image inspect cnpj-intel-airflow:3.4.0 --format '{{.Os}}/{{.Architecture}} {{.Id}}'
linux/amd64 sha256:657ba5bed38f6cd51327dcc258d7fc2ce9ff4e80819886f6eb3a9be1f2c7e142
$ docker exec cnpj-intel-5861-worker crictl images | grep cnpj-intel-airflow
docker.io/library/cnpj-intel-airflow            3.4.0                ffa47459c20f0       683MB
```

O script rodou `docker build --platform linux/amd64`, `kind load docker-image` e Helm; não fez push. `docker.io/library` é a normalização local de um tag sem registry no containerd, não um pull da imagem da aula. O pod tem `imagePullPolicy: Never`.

```text
$ airflow dags unpause cnpj_market
dag_id      | is_paused
============+==========
cnpj_market | True
$ airflow dags trigger cnpj_market --run-id cnpj-git-demo-20261203025231 --conf {month:2026-11,mode:demo} -o json
[{"dag_id":"cnpj_market","run_id":"cnpj-git-demo-20261203025231","state":"queued"}]
$ airflow dags list-runs cnpj_market -o json (run selected)
cnpj-git-demo-20261203025231 state=success
$ kubectl -n airflow get pods -l dag_id=cnpj_market,run_id=cnpj-git-demo-20261203025231,kubernetes_executor=True -w (selected changes)
cnpj-market-build-gold-3o2hmwj3        0/1   Completed           0     7s
cnpj-market-build-gold-3o2hmwj3        0/1   Completed           0     8s
cnpj-market-build-gold-3o2hmwj3        0/1   Completed           0     9s
cnpj-market-build-gold-3o2hmwj3        1/1   Running             0     0s
cnpj-market-build-mart-kwspl67w        0/1   Completed           0     7s
cnpj-market-build-mart-kwspl67w        0/1   Completed           0     8s
cnpj-market-build-mart-kwspl67w        1/1   Running             0     0s
cnpj-market-build-silver-5v3fj8nj      0/1   Completed           0     7s
cnpj-market-build-silver-5v3fj8nj      0/1   Completed           0     8s
cnpj-market-build-silver-5v3fj8nj      0/1   Completed           0     9s
cnpj-market-build-silver-5v3fj8nj      1/1   Running             0     0s
cnpj-market-build-silver-nuff7wxq      0/1   Completed           0     7s
cnpj-market-build-silver-nuff7wxq      0/1   Completed           0     8s
cnpj-market-build-silver-nuff7wxq      0/1   Completed           0     9s
cnpj-market-build-silver-nuff7wxq      1/1   Running             0     0s
cnpj-market-build-silver-r1rpsfrr      0/1   Completed           0     7s
cnpj-market-build-silver-r1rpsfrr      0/1   Completed           0     8s
cnpj-market-build-silver-r1rpsfrr      0/1   Completed           0     9s
cnpj-market-build-silver-r1rpsfrr      1/1   Running             0     0s
cnpj-market-build-silver-sb04kp0a      0/1   Completed           0     7s
cnpj-market-build-silver-sb04kp0a      0/1   Completed           0     8s
cnpj-market-build-silver-sb04kp0a      0/1   Completed           0     9s
cnpj-market-build-silver-sb04kp0a      1/1   Running             0     0s
cnpj-market-build-silver-uwhcxrpd      0/1   Completed           0     7s
cnpj-market-build-silver-uwhcxrpd      0/1   Completed           0     8s
cnpj-market-build-silver-uwhcxrpd      0/1   Completed           0     9s
cnpj-market-build-silver-uwhcxrpd      1/1   Running             0     0s
cnpj-market-source-archives-gjlrv2wz   0/1   Completed           0     10s
cnpj-market-source-archives-gjlrv2wz   0/1   Completed           0     8s
cnpj-market-source-archives-gjlrv2wz   0/1   Completed           0     9s
cnpj-market-source-archives-gjlrv2wz   1/1   Running             0     0s
$ kubectl get pods -n airflow -l dag_id=cnpj_market,run_id=cnpj-git-demo-20261203025231,kubernetes_executor=True
NAME                                   PHASE       TASK              MAP_INDEX   IMAGE                      PULL    NODE
cnpj-market-build-gold-3o2hmwj3        Succeeded   build_gold        <none>      cnpj-intel-airflow:3.4.0   Never   cnpj-intel-5861-worker
cnpj-market-build-mart-kwspl67w        Succeeded   build_mart        <none>      cnpj-intel-airflow:3.4.0   Never   cnpj-intel-5861-worker
cnpj-market-build-silver-5v3fj8nj      Succeeded   build_silver      1           cnpj-intel-airflow:3.4.0   Never   cnpj-intel-5861-worker
cnpj-market-build-silver-nuff7wxq      Succeeded   build_silver      2           cnpj-intel-airflow:3.4.0   Never   cnpj-intel-5861-worker
cnpj-market-build-silver-r1rpsfrr      Succeeded   build_silver      4           cnpj-intel-airflow:3.4.0   Never   cnpj-intel-5861-worker
cnpj-market-build-silver-sb04kp0a      Succeeded   build_silver      3           cnpj-intel-airflow:3.4.0   Never   cnpj-intel-5861-worker
cnpj-market-build-silver-uwhcxrpd      Succeeded   build_silver      0           cnpj-intel-airflow:3.4.0   Never   cnpj-intel-5861-worker
cnpj-market-source-archives-gjlrv2wz   Succeeded   source_archives   <none>      cnpj-intel-airflow:3.4.0   Never   cnpj-intel-5861-worker
$ kubectl -n airflow exec cnpj-market-source-archives-gjlrv2wz -c base -- bash (python -V; airflow version; duckdb.__version__)
Python 3.13.18
3.4.0
2.0.0
$ kubectl get pods -n airflow -o json (task cardinality and status check)
{"total":8,"completed":8,"distinct_task_index":8}
$ kubectl -n airflow logs cnpj-market-build-gold-3o2hmwj3 -c base (bundle and result only)
DAG bundles loaded: cnpj-git
Filling up the DagBag from /tmp/airflow/dag_bundles/cnpj-git/versions/bd0657b7e7d00344eadced8ba2c9329ec2417480/dags/cnpj_market.py
Done. Returned value was: {'file': '/cnpj-data/demo/gold/month=2026-11/establishments.parquet', 'rows': 384, 'unmatched': 0, 'conflicts': 0, 'seconds': 0.032, 'bytes': 21404}
$ kubectl -n airflow logs cnpj-market-build-mart-kwspl67w -c base (bundle and result only)
DAG bundles loaded: cnpj-git
Filling up the DagBag from /tmp/airflow/dag_bundles/cnpj-git/versions/bd0657b7e7d00344eadced8ba2c9329ec2417480/dags/cnpj_market.py
Done. Returned value was: {'file': '/cnpj-data/demo/mart/month=2026-11/establishments.parquet', 'rows': 310, 'seconds': 0.031, 'bytes': 4845}
exit=0
```

Conferência independente dos Parquets copiados do worker; a contagem de grupos do mart não é a contagem de estabelecimentos.

```text
$ kubectl -n airflow get pod cnpj-market-build-mart-kwspl67w -o json (allowed mounts)
{"paths":[{"name":"dag-origin","path":"/opt/course/dag-origin/repo.git"},{"name":"cnpj-data","path":"/opt/course/cnpj-data"}],"mounts":[{"name":"dag-origin","mountPath":"/opt/course/dag-origin/repo.git","readOnly":true},{"name":"cnpj-data","mountPath":"/cnpj-data","readOnly":null}]}
$ uv run --locked python (conferência Parquet no host)
mart groups, establishments, active: (310, 384, 384)
gold rows, unmatched: (384, 0)
mart regions: [('MG', 128), ('RJ', 128), ('SP', 128)]
exit=0
```

Duração da execução do script de prova (inclui espera e snapshots): 63 s. O pico por pod e o processamento do mês integral em pods não foram medidos neste recorte.




