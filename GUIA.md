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

## Aula 3.4 — a DAG mapeada, um pod por task

```bash
k=(kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow)
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags unpause cnpj_market
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags trigger cnpj_market \
  --conf '{"month":"2026-11","mode":"demo"}'
"${k[@]}" get pods -l dag_id=cnpj_market,kubernetes_executor=True -w
```

**Na tela:** oito pods (`source_archives`, cinco `build_silver` mapeadas, `build_gold`, `build_mart`) em `Completed`, run `success` em **52 s**; gold `rows=384 unmatched=0 conflicts=0` e mart `rows=310`. **Erro provável:** menos pods que o esperado = `mode=full` sem os 23 arquivos; `max_active_tis_per_dag=1` faz a silver rodar em série, então não espere oito pods simultâneos. Run parado em `queued` = executor sem permissão de criar pods; confira `allowPodLaunching`.

## Aula 3.5 — escala: o mês completo no kind

```bash
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags trigger cnpj_market \
  --conf '{"month":"2026-11","mode":"full"}'
"${k[@]}" get pods -l dag_id=cnpj_market,kubernetes_executor=True -w
```

**Na tela (medido em 03/12):** **26 pods** (`1 source + 23 silver + gold + mart`), `success` em **589 s**, gold `74.373.417` com `conflicts=51` e mart `551.947`. Disco: **~40 GB** livres no worker (32,3 GB em repouso, 40,5 GB de pico com spill do DuckDB). **Erro provável:** pod `Evicted` ou `OOMKilled` em gold = limite de 4 GiB apertado para o mês; o pico `memory.peak` encosta no teto por page cache. Disco cheio no meio do gold = limpe `full/tmp` e libere espaço; o spill some ao fechar a conexão.

**A validar no cluster atual:** o mês completo não foi reexecutado depois da renomeação; os números são da execução anterior no kind ([escala-3.4.0.md](EVIDENCE/escala-3.4.0.md)).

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

**Na tela:** `keda-signal-db` `Running`, `keda-signal-worker` em `0/0` (zero réplicas em repouso), tabela `validation_jobs` vazia. **Erro provável:** worker em `CrashLoopBackOff` com `password authentication failed` = LF no arquivo de senha; o manifesto remove o LF e recria o `PGPASSWORD`. Namespace `cnpj-intel` sem quota = rode `fundamentals-up.sh` antes.

## Aula 4.2 — 0 → 2 → 0

```bash
bash scripts/keda-smoke.sh
```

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

Na tela: Prometheus e Grafana `Running`; no dashboard `http://127.0.0.1:13000/d/cnpj-demo/cnpj-demo`, **384** estabelecimentos no mart de `2026-11`. Use `admin` e a senha gerada em `.local/observability/grafana-admin-password`; não mostre o arquivo na gravação. Se `13000:3000` falhar, encaminhe para **80**, porta do Service. Se o painel estiver vazio, confirme que o mart do DAG existe e que `/api/v1/query` retorna `cnpj_pipeline_mart_estabelecimentos`; `up=1` não prova o resultado. [Frame e saídas](EVIDENCE/observabilidade.md).

**Aula 5.2:** no mesmo smoke, a regra `cnpj_pipeline_mart_estabelecimentos > 300` dispara. Mostre `tail -1 .local/alerts/alertas.log` com `firing value=384 threshold=300`. O limiar é didático; não há destino de e-mail ou Slack.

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
Argo CD API healthy (version v3.6.4); sync demo lives in the argo-demo Application (infra/argo/demo).
Created Workflow argo-smoke-2bgtv
Workflow argo-smoke-2bgtv phase=Succeeded; output: argo-workflows-local-proof: ok
```

Sete pods do Argo CD e dois do Workflows em `Running`:

```text
$ kubectl -n argocd get pods
argocd-application-controller-0 1/1 Running
argocd-applicationset-controller-… 1/1 Running
argocd-dex-server-… 1/1 Running
argocd-notifications-controller-… 1/1 Running
argocd-redis-… 1/1 Running
argocd-repo-server-… 1/1 Running
argocd-server-… 1/1 Running
$ kubectl -n argo get workflow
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
NAME        SYNC     HEALTH    REVISION                                   PHASE
argo-demo   Synced   Healthy   51fa46f5aaa98215bb594bb7da57e9b3a1a95d30   Succeeded
$ kubectl -n argo-demo get configmap argo-demo-proof -o jsonpath='{.metadata.namespace}/{.data.created-by}'
argo-demo/argocd-application
```

O `REVISION` é o commit do bare local: muda a cada commit, e o que importa na tela é `SYNC=Synced`, `HEALTH=Healthy` e `REVISION` igual ao `git rev-parse HEAD`.

**Erro provável:** `ComparisonError … app path does not exist` = o arquivo do caminho ainda não está commitado no bare (Argo lê Git, não o diretório de trabalho); commite, rode `scripts/airflow-git-bundle-up.sh` e anote `argocd.argoproj.io/refresh=normal`. `repository not found` = o bare foi recriado por um refresh e o hostPath do repo-server ficou no diretório antigo; reinicie o repo-server (comando acima). `file://` recusado = o hostPath do bare não está montado no repo-server; refaça o patch e espere o rollout. Workflow falhando com `workflowtaskresults … forbidden` = RBAC namespaced de `infra/argo/executor-rbac.yaml` e a ServiceAccount `course-workflow-executor`. `kubeconform` ausente = inclua `$HOME/.local/bin` no `PATH`.

Sem instalação de produção nem deploy externo: o Argo fica como manifesto aplicado e prova curta, não workload ocioso. Depois de gravar, `kubectl -n argocd delete application argo-demo` e `kubectl delete ns argo-demo` removem só a demo.
