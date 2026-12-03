# Guia de gravação — Alura 5861 (rascunho técnico)

Rode do diretório `/home/cadu/work/alura/orquestracao-em-escala-com-kubernetes`. Alvo: **linux/amd64**. No Apple Silicon, rode o kind via emulação ou numa máquina amd64; emulação não faz parte da prova. Nenhum passo abaixo usa o kubeconfig global. Versões: kind `0.33.0` (Kubernetes `1.37.0`), Helm `>=3.19.0` (desktop `4.3.0`), chart oficial `1.22.0` com override Airflow `3.4.0`, KEDA `2.17.2`, `uv 0.13.7`, Python `3.13` (`3.13.18` na imagem oficial) e DuckDB `2.0.0`.

**A divisão por aula abaixo é uma proposta de gravação, não o roteiro oficial.** O repositório não numera os vídeos; confirme os rótulos (`1.1`, `3.4`…) com o roteiro da Clara antes de gravar. O que importa aqui é o par comando → tela.

| Item | Estado | Prova |
|---|---|---|
| 1.1 inventário | **verificado** | 23 ZIPs, [pipeline.md](EVIDENCE/pipeline.md) |
| 1.2 silver/gold/mart pela CLI | **verificado** hoje com DuckDB `2.0.0` | contagens idênticas à prova com `1.4.4` |
| 2.x cluster e fundamentos | **verificado** | [fundamentos.md](EVIDENCE/fundamentos.md) |
| 3.1 helm, migração, UI | **verificado** hoje | [airflow-3.4.0.md](EVIDENCE/airflow-3.4.0.md) |
| 3.2 bundle Git | **verificado** hoje | [airflow-cnpj.md](EVIDENCE/airflow-cnpj.md) |
| 3.3 imagem e hostPath | **verificado** hoje | [imagens-3.4.0.md](EVIDENCE/imagens-3.4.0.md) |
| 3.4 DAG mapeada, 8 pods | **verificado** hoje | run `cnpj-live-head-20261203040551` |
| 3.5 mês completo | **verificado** em 03/12, **não** no cluster atual | [escala-3.4.0.md](EVIDENCE/escala-3.4.0.md) |
| 3.6 testes e versão do bundle | **verificado** | [verificacoes-3.4.0.md](EVIDENCE/verificacoes-3.4.0.md) |
| 4.1 fila e consumidor | **verificado** hoje | [keda.md](EVIDENCE/keda.md) |
| 4.2 0 → 2 → 0 | **verificado** hoje | `keda-live.log` |
| 4.3 limites da demo | leitura, sem passo de tela | [keda.md](EVIDENCE/keda.md) |

## Aula 1.1 — inventário e download

```bash
uv sync --locked
uv run --locked cnpj-intel --root .local/receita --month 2026-11 list
```

**Na tela:** `uv sync` instala 10 pacotes; o `list` mostra 23 arquivos (`10 Empresas`, `10 Estabelecimentos`, 3 referências) e, sem `--offline`, baixa o que falta. **Erro provável:** `Incomplete full source set` = competência errada ou cache incompleto; confira `--month` e rode sem `--offline` uma vez. `requires-python >=3.13,<3.14` = Python velho; `uv python install 3.13`.

## Aula 1.2 — silver → gold → mart

```bash
uv run --locked cnpj-intel --root .local/receita --month 2026-11 silver
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline gold
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline mart
```

**Na tela (mês de `2026-11`):** silver com 23 arquivos, **71.068.586** empresas e **74.373.417** estabelecimentos; gold `rows=74373417 unmatched=0 conflicts=51`; mart `rows=551947`. A soma do mart conserva os `74373417` estabelecimentos e os `28654378` ativos. **Erro provável:** `Gold join changed row count` = versão anterior à correção da chave de empresa duplicada; não desative a checagem. `Invalid Input Error` na leitura do CSV = `quote`/`escape` do parser do DuckDB; use o `read_csv` do pacote, não um parser próprio.

**A validar:** nada. Rodado neste host com DuckDB `2.0.0` em 03/12, mesma competência e mesmos ZIPs: 23 arquivos, **71.068.586** empresas, **74.373.417** estabelecimentos, gold `rows=74373417 unmatched=0 conflicts=51` (`198,171 s`) e mart `rows=551947` (`22,24 s`). As contagens são **idênticas** às da execução com `1.4.4`; os bytes dos Parquets diferem ~0,2% (`1.308.103.807` no gold, antes `1.305.815.707`), que é encoding/compressão entre versões, não linha a mais ou a menos. Não compare sha256 de arquivo entre versões do DuckDB.

## Aula 2.x — cluster, Pod, Job, CronJob e OOM

### 2.2 — cluster e recursos

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103; literais em [saidas-literal.md](EVIDENCE/saidas-literal.md).*

```
$ bash scripts/kind-up.sh
Thanks for using kind! 😊
$ kubectl get nodes
NAME                            STATUS   ROLES           AGE   VERSION
cnpj-intel-5861-control-plane   Ready    control-plane   34m   v1.37.0
cnpj-intel-5861-worker          Ready    <none>          34m   v1.37.0
```

A saída do script é a do `kind create cluster`; a última linha, `Thanks for using kind! 😊`, é a que a tela mostra.

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl cluster-info
Kubernetes control plane is running at https://127.0.0.1:42651
CoreDNS is running at https://127.0.0.1:42651/api/v1/namespaces/kube-system/services/kube-dns:dns/proxy
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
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

**Corte:** esta leitura não é de cluster recém-criado — ela mostra a ordem em que os namespaces nasceram na sessão de 03/12 (airflow, depois cnpj-intel, keda, monitoring, argo/argocd). Em cluster recém-criado a tela mostra só os cinco namespaces do kind; a comparação com a lista acima é o que se explica em vídeo.

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl describe node cnpj-intel-5861-worker   (trecho Allocatable)
Allocatable:
  cpu:                12
  ephemeral-storage:  1022060990464
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             32777104Ki
  pods:               110
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl describe node cnpj-intel-5861-worker   (trecho Allocated resources)
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests      Limits
  --------           --------      ------
  cpu                2200m (18%)   2250m (18%)
  memory             4018Mi (12%)  10Gi (31%)
  ephemeral-storage  0 (0%)        0 (0%)
  hugepages-1Gi      0 (0%)        0 (0%)
  hugepages-2Mi      0 (0%)        0 (0%)
```

### 2.3 — Pods, Jobs e CronJobs

Os quatro objetos moram num arquivo só:

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ grep -rln 'kind: Pod\|kind: Job\|kind: CronJob' --include='*.yaml' . | sort
./infra/fundamentals/namespace.yaml
./infra/observability/prometheus.yaml
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ grep -n 'image:' infra/fundamentals/namespace.yaml
74:      image: busybox:1.37.0@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec
108:      image: python:3.13.7-alpine@sha256:9ba6d8cbebf0fb6546ae71f2a1c14f6ffd2fdab83af7fa5669734ef30ad48844
150:          image: busybox:1.37.0@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec
195:              image: busybox:1.37.0@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec
```

(74 = Pod `fundamentals-normal`; 108 = Pod `fundamentals-oom`; 150 = Job; 195 = CronJob.)

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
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

O script faz um `kubectl apply` só, com `infra/fundamentals/namespace.yaml` — os quatro objetos moram no mesmo arquivo, e é daí que vêm as linhas `created`. O Secret é gerado localmente e não entra no repo.

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl wait --for=condition=Ready pod/fundamentals-normal --timeout=60s
pod/fundamentals-normal condition met
$ kubectl wait --for=condition=Complete job/fundamentals-job --timeout=90s
job.batch/fundamentals-job condition met
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl get pods
NAME                             READY   STATUS      RESTARTS   AGE
fundamentals-job-mqs7f           0/1     Completed   0          5s
fundamentals-normal              1/1     Running     0          5s
fundamentals-oom                 0/1     OOMKilled   0          5h58m
keda-signal-db-8bb7dcdcc-mmfqh   1/1     Running     0          5h57m
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl logs pod/fundamentals-normal
(sem saída)
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl get jobs
NAME               STATUS     COMPLETIONS   DURATION   AGE
fundamentals-job   Complete   1/1           5s         5s
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl logs job/fundamentals-job
job-complete
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl get cronjob fundamentals-cronjob
NAME                   SCHEDULE       TIMEZONE   SUSPEND   ACTIVE   LAST SCHEDULE   AGE
fundamentals-cronjob   */15 * * * *   <none>     False     0        30s             9m43s
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl get jobs
NAME                            STATUS     COMPLETIONS   DURATION   AGE
fundamentals-cronjob-29938215   Complete   1/1           4s         30s
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl get pods
NAME                                  READY   STATUS      RESTARTS   AGE
fundamentals-cronjob-29938215-668v4   0/1     Completed   0          30s
fundamentals-normal                   1/1     Running     0          9m43s
fundamentals-oom                      0/1     OOMKilled   0          6h8m
keda-signal-db-8bb7dcdcc-mmfqh        1/1     Running     0          6h7m
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl logs fundamentals-cronjob-29938215-668v4
cronjob-ran
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl get job fundamentals-cronjob-29938215 -o jsonpath='{.metadata.ownerReferences[0].kind}/{.metadata.ownerReferences[0].name}'
CronJob/fundamentals-cronjob
```

O Job avulso tem `ttlSecondsAfterFinished: 300` e some em ~5 min; o Job filho do CronJob só nasce a cada 15 min; o Pod normal não imprime log — o log com conteúdo é o do Job e o do CronJob.

O tempo até o Job filho nascer **NÃO CAPTURADO — corte dito no vídeo**: não foi cronometrado. O registro mostra o filho `fundamentals-cronjob-29938215` com `AGE 30s` enquanto o CronJob marcava `9m43s`, e o schedule é `*/15`.

```bash
bash scripts/kind-up.sh
bash scripts/fundamentals-up.sh
k=(kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n cnpj-intel)
"${k[@]}" get all
"${k[@]}" get cronjob fundamentals-cronjob
"${k[@]}" describe pod fundamentals-oom
```

**Na tela:** `kind create cluster` termina com `Thanks for using kind!`; dois nós `Ready` em `v1.37.0`; Job `Complete 1/1`; CronJob `*/15 * * * *`; pod de exercício com `Reason: OOMKilled` e `Exit Code: 137`. **Erro provável:** `node is not owned by this repo` = cluster de outra cópia; rode `scripts/down.sh` desta cópia. O OOM ainda em `ContainerCreating` = espere 10 s e repita o `describe`.

## Aula 3.1 — Airflow no kind: helm, migração e UI

```bash
bash scripts/up.sh
kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow \
  port-forward svc/cnpj-intel-5861-api-server 8080:8080
```

**Na tela:** `helm upgrade --install cnpj-intel-5861 apache-airflow/airflow --version 1.22.0 …`, `STATUS: deployed`, Job de migração `Complete` com `Database migration done!`, **seis pods `Running`** (scheduler, dag-processor, api-server, triggerer, postgresql, statsd), os Jobs de migração e de criação de usuário `Completed` (o Helm os remove depois) e `HTTP 200` na raiz. O serviço é `api-server`, não `webserver`. **Erro provável:** migração em `CrashLoopBackOff` com `password authentication failed` = segredo com LF extra; `scripts/airflow-up.sh` monta a URI com `quote_from_bytes`. `8080` ocupada = `18081:8080`. `helm.airflow.apache.org` responde `000`; o repo é `https://airflow.apache.org`.

## Aula 3.2 — DAGs vindo de um bundle Git local

```bash
head -n 4 infra/airflow/git-bundle-values.yaml
kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow \
  logs deploy/cnpj-intel-5861-dag-processor -c dag-processor | grep 'DAG bundles loaded'
```

**Na tela:** o `kwargs` com `classpath`, `tracking_ref: master`, `subdir: dags`, `repo_url: file:///opt/course/dag-origin/repo.git`; no log, `DAG bundles loaded: cnpj-git` e `Connection not found but repo_url provided, continuing without Airflow connection … git_conn_id=None`. **Erro provável:** nenhum bundle carregado = `tracking_ref` diferente do branch (`git branch --show-current`); no kind, o caminho dentro do nó é `/opt/course/dag-origin/repo.git`, não o do host.

## Aula 3.3 — imagem da pipeline e o hostPath

```bash
node=cnpj-intel-5861-worker
docker exec "$node" install -d -o 50000 -g 0 -m 0750 /opt/course/cnpj-data
docker cp .local/receita/git-bundle-demo-34 "$node:/opt/course/cnpj-data/demo"
docker exec "$node" chown -R 50000:0 /opt/course/cnpj-data/demo
bash scripts/airflow-cnpj-up.sh
```

**Na tela:** build `linux/amd64` com `uv export --locked`, `kind load docker-image cnpj-intel-airflow:3.4.0`, `REVISION` nova do release e `CNPJ DAG ready`. **Erro provável:** `ErrImageNeverPull` = tag ausente no nó; repita o `kind load` e confira `imagePullPolicy: Never`. `/cnpj-data` inexistente no pod = hostPath não criado no worker; os três primeiros comandos são obrigatórios.

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ helm -n airflow list
NAME           	NAMESPACE	REVISION	UPDATED                               	STATUS  	CHART         	APP VERSION
cnpj-intel-5861	airflow  	8       	2026-12-03 07:03:51.02775005 -0300 -03	deployed	airflow-1.22.0	3.2.2
```

`CHART` é `airflow-1.22.0` e `APP VERSION 3.2.2` é metadado do chart; os pods rodam `apache/airflow:3.4.0` por override no values.

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103; literais em [saidas-literal.md](EVIDENCE/saidas-literal.md) e [airflow-3.4.0.md](EVIDENCE/airflow-3.4.0.md).*

```
$ helm upgrade --install cnpj-intel-5861 apache-airflow/airflow --version 1.22.0 --namespace "$NS" --kubeconfig "$KCFG" --kube-context "$CTX" --values "$ROOT/infra/airflow/values.yaml" --values "$ROOT/infra/airflow/git-bundle-values.yaml" --hide-notes --wait --wait-for-jobs --timeout 10m
Release "cnpj-intel-5861" does not exist. Installing it now.
NAME: cnpj-intel-5861
LAST DEPLOYED: Wed Dec  2 23:43:51 2026
NAMESPACE: airflow
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
TEST SUITE: None
deployment "cnpj-intel-5861-api-server" successfully rolled out
Airflow ready: http://127.0.0.1:18080 (NodePort 30080).
$ kubectl -n airflow get pods
NAME                                             READY   STATUS      RESTARTS      AGE
cnpj-intel-5861-api-server-6c6bb6d5c4-49sh2      1/1     Running     0             104s
cnpj-intel-5861-create-user-lk7cs                0/1     Completed   2 (59s ago)   103s
cnpj-intel-5861-dag-processor-6f47f8bdbd-jqwhx   2/2     Running     0             104s
cnpj-intel-5861-postgresql-0                     1/1     Running     0             103s
cnpj-intel-5861-run-airflow-migrations-b8vcp     0/1     Completed   2 (60s ago)   103s
cnpj-intel-5861-scheduler-7b8549584b-4mp5q       2/2     Running     0             104s
cnpj-intel-5861-statsd-6559877895-5r69k          1/1     Running     0             104s
cnpj-intel-5861-triggerer-0                      2/2     Running     0             103s
```

O comando acima é a linha do `scripts/airflow-up.sh` (as variáveis `$NS`, `$KCFG`, `$CTX` são do script); a saída é a do cold boot registrado em `airflow-3.4.0.md`.

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl -n airflow get pods -o jsonpath='{range .items[*]}{.spec.containers[*].image}{"\n"}{end}' | sort -u
apache/airflow:3.4.0
apache/airflow:3.4.0 apache/airflow:3.4.0
cnpj-intel-airflow:3.4.0
docker.io/bitnamilegacy/postgresql@sha256:8a7826fa70627ffd2d90d60356be4e8978b051934aaf3e685bf363d550cec487
quay.io/prometheus/statsd-exporter:v0.30.0
```

Imagem local chegando no nó:

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kind load docker-image cnpj-intel-airflow:3.4.0 --name cnpj-intel-5861
Image: "cnpj-intel-airflow:3.4.0" with ID "sha256:cf9cdd6452e63b2cfd00dcd3e3f22b8a7007fcf68e62f8cd06c1abb03f3d56cb" not yet present on node "cnpj-intel-5861-worker", loading...
Image: "cnpj-intel-airflow:3.4.0" with ID "sha256:cf9cdd6452e63b2cfd00dcd3e3f22b8a7007fcf68e62f8cd06c1abb03f3d56cb" not yet present on node "cnpj-intel-5861-control-plane", loading...
```

O `kind load` imprime "not yet present … loading…" mesmo quando a imagem já está no nó.

Quem roda a nossa imagem e com que política — lido dos pods de um run:

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103; literal em [imagens-3.4.0.md](EVIDENCE/imagens-3.4.0.md).*

```
$ kubectl -n airflow get pods -l run_id=cnpj-git-full-20261203031320 -o custom-columns=TASK:.metadata.labels.task_id,IMAGE:.spec.containers[0].image,POLICY:.spec.containers[0].imagePullPolicy --no-headers | sort -u
build_gold        cnpj-intel-airflow:3.4.0   Never
build_mart        cnpj-intel-airflow:3.4.0   Never
build_silver      cnpj-intel-airflow:3.4.0   Never
source_archives   cnpj-intel-airflow:3.4.0   Never
```

Tamanho da imagem construída:

```
$ docker image inspect cnpj-intel-airflow:3.4.0 --format '{{.Os}}/{{.Architecture}} size={{.Size}}'
linux/amd64 size=3276792325
```

O fim do `docker build` **NÃO CAPTURADO — corte dito no vídeo**: a saída do build não foi colada; o tamanho acima é a medição feita depois, no host. A linha `Image:` do `describe` de um pod de task também **NÃO CAPTURADO — corte dito no vídeo** (o registro guarda a coluna `IMAGE`/`POLICY` acima, não o `describe`).

O erro da 3.3, na tela, e como sai:

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl -n errprobe describe pod pull-probe   (seção Containers)
Containers:
  pull-probe:
    Container ID:  
    Image:         cnpj-intel-airflow:0.0.0-probe
    Image ID:      
    Port:          <none>
    Host Port:     <none>
    Command:
      sleep
      30
    State:          Waiting
      Reason:       ErrImageNeverPull
    Ready:          False
    Restart Count:  0
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ kubectl -n errprobe describe pod pull-probe   (Events)
Events:
  Type     Reason             Age              From               Message
  ----     ------             ----             ----               -------
  Normal   Scheduled          2s               default-scheduler  Successfully assigned errprobe/pull-probe to cnpj-intel-5861-worker
  Warning  ErrImageNeverPull  2s (x2 over 2s)  kubelet            spec.containers{pull-probe}: Container image "cnpj-intel-airflow:0.0.0-probe" is not present with pull policy of Never
  Warning  Failed             2s (x2 over 2s)  kubelet            spec.containers{pull-probe}: Error: ErrImageNeverPull
```

O erro foi reproduzido com uma tag que não existe (`cnpj-intel-airflow:0.0.0-probe`) num namespace descartável (`errprobe`), porque a `3.4.0` já está nos dois nós; com `imagePullPolicy: Never` o kubelet diz `ErrImageNeverPull`, nunca `ImagePullBackOff`.

## Aula 3.4 — a DAG mapeada, um pod por task

```bash
k=(kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow)
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags unpause cnpj_market
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags trigger cnpj_market \
  --conf '{"month":"2026-11","mode":"demo"}'
"${k[@]}" get pods -l dag_id=cnpj_market,kubernetes_executor=True -w
```

**Na tela:** oito pods (`source_archives`, cinco `build_silver` mapeadas, `build_gold`, `build_mart`) em `Completed`, run `success` em **52 s**; gold `rows=384 unmatched=0 conflicts=0` e mart `rows=310`. **Erro provável:** menos pods que o esperado = `mode=full` sem os 23 arquivos; `max_active_tis_per_dag=1` faz a silver rodar em série, então não espere oito pods simultâneos. Run parado em `queued` = executor sem permissão de criar pods; confira `allowPodLaunching`.

O que sobra depois do run, e o log de uma task com texto do projeto:

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103; literais em [saidas-literal.md](EVIDENCE/saidas-literal.md) e [airflow-cnpj.md](EVIDENCE/airflow-cnpj.md).*

```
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

$ kubectl -n airflow logs cnpj-market-build-gold-<pod> -c base | grep 'Returned value'
Done. Returned value was: {'file': '/cnpj-data/demo/gold/month=2026-11/establishments.parquet', 'rows': 384, 'unmatched': 0, 'conflicts': 0, 'seconds': 0.032, 'bytes': 21404}
```

Os oito pods ficam no namespace depois do run (`delete_worker_pods=False`). No modo demo o pico simultâneo é **1 pod** — a silver é serial; no mês completo o pico medido foi 2 ([errata](EVIDENCE/escala-3.4.0-errata.md)).

Onde mora o `src/` quando a task roda:

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ grep -n 'COPY\|no-emit-project' Dockerfile
6:COPY pyproject.toml uv.lock ./
8:    && uv export --locked --no-dev --no-emit-project --output-file /tmp/requirements.txt \
```

*Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.*

```
$ grep -n 'mountPath\|mount_path' infra/airflow/values.yaml infra/airflow/git-bundle-values.yaml dags/cnpj_market.py
infra/airflow/values.yaml:60:  mountPath: /opt/airflow/dags
infra/airflow/values.yaml:70:    mountPath: /opt/airflow/dags
infra/airflow/git-bundle-values.yaml:20:    mountPath: /opt/course/dag-origin/repo.git
dags/cnpj_market.py:43:                    volume_mounts=[k8s.V1VolumeMount(name="cnpj-data", mount_path="/cnpj-data")],
```

A imagem copia só `pyproject.toml` e `uv.lock`; o `src/` chega pelo clone do `GitDagBundle` em `/tmp/airflow/dag_bundles/cnpj-git/versions/<sha>/src`, e o DAG aponta `Path(__file__).parent.parent / "src"` — o código mora no bundle, não na imagem e não em volume.

## Aula 3.5 — escala: o mês completo no kind

```bash
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags trigger cnpj_market \
  --conf '{"month":"2026-11","mode":"full"}'
"${k[@]}" get pods -l dag_id=cnpj_market,kubernetes_executor=True -w
```

**Não roda ao vivo — o corte é declarado em voz alta.** O mês completo não é executado na gravação: a prova é a medição já registrada em 03/12 no kind ([escala-3.4.0.md](EVIDENCE/escala-3.4.0.md)), no run `cnpj-git-full-20261203031320`: `state=success` em **589 s**, gold `74373417` (`unmatched=0`, `conflicts=51`) e mart `551947`. Foram **26 pods** no total (`1 source + 23 silver + gold + mart`; 25 `Succeeded` e 1 ainda `Running` no instante do snapshot, com `exit=0`), mas a silver é **serial** — `max_active_tis_per_dag=1` — e o pico simultâneo medido foi **2 pods**, o gold sobre o último silver. Disco: 32,3 GB em repouso e **40,5 GB de pico** com o spill do DuckDB. **Erro provável:** pod `Evicted` ou `OOMKilled` em gold = limite de 4 GiB apertado para o mês; o pico `memory.peak` encosta no teto por page cache. Disco cheio no meio do gold = limpe `full/tmp` e libere espaço; o spill some ao fechar a conexão.

Repetir o mês completo no kind para provar idempotência segue **NÃO VERIFICADO**; o que está provado é a paridade entre desktop e pods sobre a mesma entrada ([errata](EVIDENCE/escala-3.4.0-errata.md)).

## Aula 3.6 — testes, versão do bundle e reprodutibilidade

```bash
make check
git rev-parse HEAD
"${k[@]}" logs "$("${k[@]}" get pods -l dag_id=cnpj_market,task_id=build_gold -o jsonpath='{.items[0].metadata.name}')" -c base \
  | grep 'Filling up the DagBag'
```

**Na tela:** `13 passed`, Ruff e `ty` limpos, `uv lock --check` resolvido; o `Filling up the DagBag` aponta para `…/versions/<sha>/dags/cnpj_market.py` com o **mesmo `<sha>`** do `HEAD`. **Erro provável:** sha do bundle atrás do HEAD = você commitou depois do último parse; rode `bash scripts/airflow-git-bundle-up.sh` e `kubectl -n airflow rollout restart deploy/cnpj-intel-5861-dag-processor`, senão a tela mente sobre o código executado.

## Aula 4.1 — a fila PostgreSQL e o consumidor

```bash
bash scripts/fundamentals-up.sh
bash scripts/keda-up.sh
kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n cnpj-intel get deploy,pods
```

Saída registrada em [keda.md](EVIDENCE/keda.md):

```text
$ bash scripts/keda-up.sh
Release "keda" does not exist. Installing it now.
NAME: keda
LAST DEPLOYED: Wed Dec  2 22:00:32 2026
NAMESPACE: keda
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
TEST SUITE: None
[notas do chart omitidas]
deployment "keda-operator" successfully rolled out
configmap/keda-signal-db-init created
service/keda-signal-db created
deployment.apps/keda-signal-db created
deployment.apps/keda-signal-worker created
triggerauthentication.keda.sh/keda-signal-db-auth created
scaledobject.keda.sh/keda-signal-worker created
Waiting for deployment "keda-signal-db" rollout to finish: 0 of 1 updated replicas are available...
deployment "keda-signal-db" successfully rolled out
KEDA 2.17.2 and PostgreSQL-backed synthetic scaler applied to kind-cnpj-intel-5861.
exit=0
```

**Na tela:** `keda-signal-db` `Running`, `keda-signal-worker` em `0/0` (zero réplicas em repouso), tabela `validation_jobs` vazia. **Erro provável:** worker em `CrashLoopBackOff` com `password authentication failed` = LF no arquivo de senha; o manifesto remove o LF e recria o `PGPASSWORD`. Namespace `cnpj-intel` sem quota = rode `fundamentals-up.sh` antes.

## Aula 4.2 — 0 → 2 → 0

```bash
bash scripts/keda-smoke.sh
```

Saída registrada em [keda.md](EVIDENCE/keda.md):

```text
$ bash scripts/keda-smoke.sh
PostgreSQL active-row count: 0
scaledobject.keda.sh/keda-signal-worker condition met
worker replicas: desired=0 actual=0 ready=0

--- initial metric and HPA ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE    FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     True    Unknown   Unknown    Unknown   postgresql   keda-signal-db-auth   44s
NAME                          REFERENCE                       TARGETS             MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   <unknown>/1 (avg)   1         2         0          0s
s0-postgresql target=1 current=

$ kubectl get pods -w -l app.kubernetes.io/name=keda-signal-worker
PostgreSQL active-row count: 2
NAME                                  READY   STATUS    RESTARTS   AGE
keda-signal-worker-5679cbbc68-fwzzz   0/1     Pending   0          0s
keda-signal-worker-5679cbbc68-fwzzz   0/1     Pending   0          0s
keda-signal-worker-5679cbbc68-fwzzz   0/1     ContainerCreating   0          0s
keda-signal-worker-5679cbbc68-fwzzz   0/1     ContainerCreating   0          1s
keda-signal-worker-5679cbbc68-fwzzz   1/1     Running             0          1s
keda-signal-worker-5679cbbc68-bcqnf   0/1     Pending             0          0s
keda-signal-worker-5679cbbc68-bcqnf   0/1     Pending             0          0s
keda-signal-worker-5679cbbc68-bcqnf   0/1     ContainerCreating   0          0s
keda-signal-worker-5679cbbc68-bcqnf   0/1     ContainerCreating   0          1s
keda-signal-worker-5679cbbc68-bcqnf   1/1     Running             0          1s
worker replicas: desired=2 actual=2 ready=2

--- active synthetic metric (expected 2 replicas) ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE    FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     False   Unknown   False      Unknown   postgresql   keda-signal-db-auth   60s
NAME                          REFERENCE                       TARGETS     MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   2/1 (avg)   1         2         1          16s
s0-postgresql target=1 current=2
PostgreSQL active-row count: 0
keda-signal-worker-5679cbbc68-bcqnf   1/1     Terminating         0          10s
keda-signal-worker-5679cbbc68-fwzzz   1/1     Terminating         0          20s
keda-signal-worker-5679cbbc68-bcqnf   1/1     Terminating         0          10s
keda-signal-worker-5679cbbc68-fwzzz   1/1     Terminating         0          20s
worker replicas: desired=0 actual=0 ready=0

--- quiet synthetic metric (expected 0 replicas) ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE   FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     True    False    False      Unknown   postgresql   keda-signal-db-auth   70s
NAME                          REFERENCE                       TARGETS     MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   2/1 (avg)   1         2         1          26s
s0-postgresql target=1 current=2
KEDA PostgreSQL metric smoke passed: 0 -> 2 -> 0 ready workers.
exit=0
```

O manifesto do alvo, como está no repo (`infra/keda/workloads.yaml`):

```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: keda-signal-worker
  namespace: cnpj-intel
spec:
  scaleTargetRef:
    name: keda-signal-worker
  pollingInterval: 5
  cooldownPeriod: 10
  minReplicaCount: 0
  maxReplicaCount: 2
```

`kubectl get scaledobject` e `kubectl get hpa` estão no bloco acima. `kubectl top pods` **NÃO CAPTURADO — corte dito no vídeo**: não há leitura de `top` no registro de EVIDENCE para os workers do KEDA.

**Na tela:** `worker replicas: desired=0 actual=0 ready=0` → `desired=2 actual=2 ready=2` → `0/0` de novo; duas linhas `done` com consumidores diferentes e `KEDA PostgreSQL job smoke passed`. **Erro provável:** um consumidor some antes de gravar `done` = estabilização curta; mantenha `scaleDown.stabilizationWindowSeconds: 60`. Não apague job em execução para forçar a volta a zero.

## Aula 4.3 — limites da demonstração

Não é passo de tela; é o que dizer se perguntarem. O KEDA escala **o Deployment do laboratório**, não workers do Airflow KubernetesExecutor (que não existem aqui). A fila não tem lease nem retry: pod morto no meio deixa o job preso em `running` e o alvo fica em 1 réplica. O checksum é de metadados (nome + bytes), não abre o ZIP, e a pausa de 32 s é artificial. O HPA pode mostrar uma amostra atrasada depois que as réplicas caem.

---

## Aula 5 — Prometheus e Grafana: o número produzido pelo DAG

Prometheus `2.55.1`; Grafana `11.6.0` (chart `8.11.3`). Depois do run de `cnpj_market`:

```bash
bash scripts/observability-up.sh
kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n monitoring get pods
bash scripts/observability-smoke.sh 384
kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n monitoring \
  port-forward svc/grafana 13000:80
```

Saída registrada em [observabilidade.md](EVIDENCE/observabilidade.md):

```text
$ bash scripts/observability-smoke.sh
Prometheus API query up: job=prometheus value=1
Grafana datasource API: uid=prometheus type=prometheus access=proxy
Grafana datasource proxy query up: job=prometheus value=1 (live Prometheus response)
exit=0

$ bash scripts/observability-smoke.sh 384
job.batch/cnpj-mart-smoke-1796267313 condition met
emitted calculated mart establishments=384 file_mtime=1796266411.5783343
$ GET /api/v1/query?query=cnpj_pipeline_mart_estabelecimentos
{"status":"success","data":{"resultType":"vector","result":[{"metric":{"__name__":"cnpj_pipeline_mart_estabelecimentos","instance":"cnpj-intel-5861-statsd.airflow.svc:9102","job":"airflow-statsd"},"value":[1796267319.183,"384"]}]}}
Grafana datasource authenticated: Prometheus
Grafana dashboard API: cnpj-demo
Grafana datasource proxy: 384
$ GET /api/v1/alerts (firing rule)
{"labels": {"alertname": "CnpjDemoVolumeAcimaDoLimiar", "instance": "cnpj-intel-5861-statsd.airflow.svc:9102", "job": "airflow-statsd", "severity": "warning"}, "annotations": {"description": "Exercise threshold (300), not a production threshold.", "summary": "CNPJ demo volume above exercise threshold"}, "state": "firing", "activeAt": "2026-12-03T03:07:23.507323907Z", "value": "3.84e+02"}
$ tail -1 .local/alerts/alertas.log
2026-12-03T00:08:39-03:00 CnpjDemoVolumeAcimaDoLimiar firing value=384 threshold=300 (exercise threshold, not production)
```

E o scrape do alvo que publica o número, lido em 03/12 14:52 UTC — `up{job="prometheus"}` acima é self-scrape e não provava isto:

```text
$ curl -s localhost:9102/metrics | grep cnpj_pipeline_mart_estabelecimentos | head -3
# HELP cnpj_pipeline_mart_estabelecimentos Metric autogenerated by statsd_exporter.
# TYPE cnpj_pipeline_mart_estabelecimentos gauge
cnpj_pipeline_mart_estabelecimentos 384
$ GET /api/v1/query?query=up{job="airflow-statsd"}
{"status":"success","data":{"resultType":"vector","result":[{"metric":{"__name__":"up","instance":"cnpj-intel-5861-statsd.airflow.svc:9102","job":"airflow-statsd"},"value":[1796309579.486,"1"]}]}}
$ GET /api/v1/targets (airflow-statsd)
airflow-statsd http://cnpj-intel-5861-statsd.airflow.svc:9102/metrics up
```

Na tela: Prometheus e Grafana `Running`; no dashboard `http://127.0.0.1:13000/d/cnpj-demo/cnpj-demo`, **384** estabelecimentos no mart de `2026-11`. Use `admin` e a senha gerada em `.local/observability/grafana-admin-password`; não mostre o arquivo na gravação. Se `13000:3000` falhar, encaminhe para **80**, porta do Service. Se o painel estiver vazio, confirme que o mart do DAG existe e que `/api/v1/query` retorna `cnpj_pipeline_mart_estabelecimentos`; `up=1` não prova o resultado. [Frame e saídas](EVIDENCE/observabilidade.md).

**Aula 5.2:** no mesmo smoke, a regra `cnpj_pipeline_mart_estabelecimentos > 300` dispara. Mostre `tail -1 .local/alerts/alertas.log` com `firing value=384 threshold=300`. O limiar é didático; não há destino de e-mail ou Slack. `on_failure_callback` não entra na gravação — nada de task vermelha de propósito nem prova de falha no kind, e o corte é dito em voz alta em vídeo (decisão de 03/12).

## Aula 6 — Argo CD e Argo Workflows: manifesto aplicado + prova curta

Argo CD **v3.6.4** e Argo Workflows **v4.1.7**, pelos manifests fixados por SHA em `scripts/argo-up.sh` — **não é chart Helm**.

```bash
bash scripts/argo-up.sh
bash scripts/argo-smoke.sh
```

**Na tela:**

```text
Argo CD v3.6.4 and Argo Workflows v4.1.7 installed and Ready in kind-cnpj-intel-5861.
BusyBox pinned OCI index includes linux/amd64 and linux/arm64
Argo CD API healthy (version v3.6.4); no Git repo configured and no sync performed.
Created Workflow argo-smoke-t9l8h
Workflow argo-smoke-t9l8h phase=Succeeded; output: argo-workflows-local-proof: ok
```

O sync de Application é passo separado, na 6.2; a execução real está em [argo-sync.md](EVIDENCE/argo-sync.md).

Sete pods do Argo CD e dois do Workflows em `Running`, lidos em 03/12 14:52 UTC com o cluster do curso de pé:

```text
$ kubectl -n argocd get pods
NAME                                                READY   STATUS    RESTARTS   AGE
argocd-application-controller-0                     1/1     Running   0          9h
argocd-applicationset-controller-84955b6657-knhc5   1/1     Running   0          9h
argocd-dex-server-867b98c584-7bnwr                  1/1     Running   0          9h
argocd-notifications-controller-67868999-rhjl8      1/1     Running   0          9h
argocd-redis-7b9f7b78dd-xxvbq                       1/1     Running   0          9h
argocd-repo-server-c7577d44-jlbg8                   1/1     Running   0          9h
argocd-server-854cd5596c-x5nz2                      1/1     Running   0          9h
$ kubectl -n argo get pods
NAME                                  READY   STATUS    RESTARTS   AGE
argo-server-56df8bd796-njv82          1/1     Running   0          9h
workflow-controller-6b75c6cc5-ms2qv   1/1     Running   0          9h
```

O Workflow da prova, registrado em 03/12 05:09; o objeto não existe mais no cluster (a leitura de agora devolve `No resources found in argo namespace`):

```text
$ kubectl -n argo get workflow (03/12 05:09)
NAME               PHASE       STARTED                FINISHED
argo-smoke-t9l8h   Succeeded   2026-12-03T05:09:51Z   2026-12-03T05:10:01Z
```

## Aula 6.2 — um sync de verdade, com Application

O `argo-smoke.sh` não sincroniza app. Para a prova de sync, o repo-server monta o **mesmo bare Git local** do bundle e uma `Application` aponta para `infra/argo/demo`:

```bash
k=(kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861)
"${k[@]}" -n argocd patch deploy argocd-repo-server --type=json -p '[{"op":"add","path":"/spec/template/spec/volumes/-","value":{"name":"local-git","hostPath":{"path":"/opt/course/dag-origin/repo.git","type":"Directory"}}},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts/-","value":{"name":"local-git","mountPath":"/opt/course/dag-origin/repo.git","readOnly":true}}]'
"${k[@]}" -n argocd apply -f - <<'YAML'
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata: {name: argo-demo, namespace: argocd}
spec:
  project: default
  source: {repoURL: 'file:///opt/course/dag-origin/repo.git', targetRevision: master, path: infra/argo/demo}
  destination: {server: https://kubernetes.default.svc, namespace: argo-demo}
  syncPolicy: {syncOptions: [CreateNamespace=true], automated: {prune: false, selfHeal: false}}
YAML
"${k[@]}" -n argocd annotate application argo-demo argocd.argoproj.io/refresh=normal --overwrite
"${k[@]}" -n argocd get application argo-demo -o custom-columns=NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status,REVISION:.status.sync.revision,PHASE:.status.operationState.phase
```

Se você acabou de rodar `scripts/airflow-git-bundle-up.sh`, reinicie o repo-server **antes** do sync: o bare é recriado com outro inode e o hostPath do pod continua preso ao diretório antigo.

```bash
"${k[@]}" -n argocd rollout restart deploy/argocd-repo-server
```

**Na tela:**

```text
$ kubectl -n argocd get application argo-demo -o jsonpath='{.status.sync.status}{" "}{.status.health.status}{" "}{.status.sync.revision}{" "}{.status.operationState.phase}'
Synced Healthy <sha> Succeeded
$ git rev-parse HEAD
<sha>
```

Os dois SHAs são iguais, e o literal medido no ciclo de 03/12 está em [argo-sync.md](EVIDENCE/argo-sync.md): o guia não fixa SHA porque nenhum commit contém o próprio hash, e um commit novo só para gravar o literal desalinharia o `REVISION` de novo. Commit novo depois disso exige repetir a ordem — commit, `airflow-git-bundle-up.sh`, `rollout restart` do repo-server, `refresh`. O que a Application criou no cluster: `kubectl -n argo-demo get configmap argo-demo-proof -o jsonpath='{.metadata.namespace}/{.data.created-by}'` → `argo-demo/argocd-application`.

**Erro provável:** `ComparisonError … app path does not exist` = o arquivo do caminho ainda não está commitado no bare (Argo lê Git, não o diretório de trabalho); commite, rode `scripts/airflow-git-bundle-up.sh` e anote `argocd.argoproj.io/refresh=normal`. `repository not found` = o bare foi recriado e o hostPath do repo-server ficou preso ao inode antigo: o `Application` fica `SYNC=Unknown` com `ComparisonError … failed to list refs: repository not found` e, dentro do pod, `ls /opt/course/dag-origin/repo.git` volta vazio enquanto o nó tem o repositório inteiro; reinicie o repo-server (comando acima) e repita o `refresh`. `file://` recusado = o hostPath do bare não está montado no repo-server; refaça o patch e espere o rollout. Workflow falhando com `workflowtaskresults … forbidden` = RBAC namespaced de `infra/argo/executor-rbac.yaml` e a ServiceAccount `course-workflow-executor`. `kubeconform` ausente = inclua `$HOME/.local/bin` no `PATH`.

Sem instalação de produção nem deploy externo: o Argo fica como manifesto aplicado e prova curta, não workload ocioso. Depois de gravar, `kubectl -n argocd delete application argo-demo` e `kubectl delete ns argo-demo` removem só a demo.
