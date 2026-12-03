# Guia de gravação — Alura 5861 (rascunho técnico)

Rode do diretório `/home/cadu/work/alura/orquestracao-em-escala-com-kubernetes`. Alvo: **linux/amd64**. No Apple Silicon, rode o kind via emulação ou numa máquina amd64; emulação não faz parte da prova. Nenhum passo abaixo usa o kubeconfig global. Alvo atual: kind `0.33.0` (Kubernetes `1.37.0`), Helm `>=3.19.0` (desktop `4.3.0`), chart oficial `1.22.0` com override Airflow `3.4.0`, KEDA `2.17.2`, `uv 0.13.7`, Python `3.13` (`3.13.18` na imagem oficial) e DuckDB `2.0.0`.

## Aula 1 — Do ZIP da Receita ao mart

```bash
uv sync --locked
uv run --locked cnpj-intel --root .local/receita --month 2026-11 list
uv run --locked cnpj-intel --root .local/receita --month 2026-11 silver
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline gold
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline mart
```

O inventário mostrou 23 ZIPs. Na execução do desktop, a silver bateu com a origem: **71.068.586 registros de empresas** e **74.373.417 de estabelecimentos**. A saída do gold trouxe `rows=74373417 unmatched=0 conflicts=51`; o mart trouxe `rows=551947`, a quantidade de grupos. A soma do mart conservou os `74373417` estabelecimentos e os `28654378` ativos. Essa prova histórica usa DuckDB `1.4.4`; não transfira seus tempos para `2.0.0`. Comandos e saídas completos em [EVIDENCE/pipeline.md](EVIDENCE/pipeline.md).

Para gravar sem depender da Receita, mantenha os ZIPs em `.local/receita/raw/2026-11/` e adicione `--offline` **antes** de `silver`. Se aparecer `Incomplete full source set`, confira a competência e tire `--offline` para buscar os faltantes. Se aparecer `Gold join changed row count`, confira se não está rodando uma versão anterior à correção da chave de empresa duplicada; não desative a checagem.

## Aula 2 — Pod, Job, CronJob e OOM no Kubernetes

```bash
bash scripts/kind-up.sh
bash scripts/fundamentals-up.sh
k=(kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n cnpj-intel)
"${k[@]}" get all
"${k[@]}" get cronjob fundamentals-cronjob
"${k[@]}" describe pod fundamentals-oom
```

Espere dois nós `Ready`, Job `Complete`, CronJob `*/15 * * * *` e `Reason: OOMKilled` / `Exit Code: 137` no pod de exercício. Se o OOM ainda não aparecer, o pod pode estar em `ContainerCreating`; confira os eventos e repita o `describe`. Se o script recusar o contexto, confira a kubeconfig do repo em vez de mudar o contexto global. [Saídas originais](EVIDENCE/fundamentos.md).

## Aula 3 — Airflow no kind: uma task, um pod

```bash
bash scripts/up.sh
kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" \
  --context kind-cnpj-intel-5861 -n airflow \
  port-forward svc/cnpj-intel-5861-api-server 8080:8080
```

`up.sh` usa o `HEAD` commitado para montar o espelho Git local. Se `git rev-parse --verify HEAD` falhar, falta o primeiro commit. Se o bundle não encontrar a ref, confira `tracking_ref` com `git branch --show-current`. Em um repositório remoto do aluno, configure `remote` e a Airflow Connection referida por `git_conn_id`; use um token autorizado de leitura na Connection, nunca no `repo_url` ou no Git. `rerun_with_latest_version` muda a escolha de versão em reruns; mantenha a versão do run original quando a aula precisar de reprodução exata.

Abra `http://127.0.0.1:8080/`. Saída verificada: `Forwarding from 127.0.0.1:8080 -> 8080` e `HTTP 200`. O serviço é `api-server`, não `webserver`. Se `8080` estiver ocupada, use `18081:8080`. O [cold boot](EVIDENCE/airflow-3.4.0.md) terminou com `Database migration done!` e ambos scheduler e api-server em `3.4.0`.

Gere o recorte real pela receita em [EVIDENCE/airflow-cnpj.md](EVIDENCE/airflow-cnpj.md), seção Etapa B. No kind novo, prepare seu hostPath e carregue a imagem local:

```bash
node=cnpj-intel-5861-worker
docker exec "$node" install -d -o 50000 -g 0 -m 0750 /opt/course/cnpj-data
docker cp .local/receita/git-bundle-demo-34 "$node:/opt/course/cnpj-data/demo"
docker exec "$node" chown -R 50000:0 /opt/course/cnpj-data/demo
bash scripts/airflow-cnpj-up.sh

k=(kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow)
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags unpause cnpj_market
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags trigger cnpj_market \
  --conf '{"month":"2026-11","mode":"demo"}'
"${k[@]}" get pods -l dag_id=cnpj_market,kubernetes_executor=True -w
```

Um run novo deve mostrar **8 pods `Completed`**: cinco tasks mapeadas de silver e três tarefas não mapeadas. Gold: `384` linhas, `unmatched=0`; mart: `310` grupos. [Frame do run verde](EVIDENCE/airflow-cnpj-run-verde.png). Com `imagePullPolicy: Never`, `ErrImageNeverPull` indica tag ausente no nó: confira `cnpj-intel-airflow:3.4.0` em build, `kind load docker-image` e pod. Não configure registry para corrigir a demo.

Para a aula de escala, copie os 23 ZIPs do mês para `/opt/course/cnpj-data/full/raw/2026-11` no worker e dispare `mode=full`:

```bash
"${k[@]}" exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow dags trigger cnpj_market \
  --conf '{"month":"2026-11","mode":"full"}'
"${k[@]}" get pods -l dag_id=cnpj_market,kubernetes_executor=True -w
```

Medido no kind do desktop: **26 pods** (`1 source + 23 silver + gold + mart`), `success` em **589 s**, gold `74.373.417` linhas com `conflicts=51`, mart `551.947` grupos. Reserve **~40 GB** livres no disco do worker: o mês ocupa 32,3 GB em repouso, mas o spill do DuckDB chega a 40,5 GB durante o gold. Nenhum dos 26 pods sofreu OOM; o `memory.peak` de gold e mart encosta no limite de 4 GiB por causa de page cache, não de RSS. Detalhes e limites em [EVIDENCE/escala-3.4.0.md](EVIDENCE/escala-3.4.0.md) e na [errata](EVIDENCE/escala-3.4.0-errata.md).

Antes de gravar, rode `make check`: 13 testes, Ruff, `ty` e `uv lock --check`. O contrato da DAG (sem dependência de pipeline no topo do arquivo) é testado por `tests/test_dag_contract.py`; evidência em [EVIDENCE/verificacoes-3.4.0.md](EVIDENCE/verificacoes-3.4.0.md).

## Aula 4 — KEDA: fila de demonstração PostgreSQL

```bash
bash scripts/fundamentals-up.sh
bash scripts/keda-up.sh
bash scripts/keda-smoke.sh
```

O alvo é o Deployment `keda-signal-worker` do laboratório, **não** workers do Airflow KubernetesExecutor. O smoke enfileira dois trabalhos de metadados dos ZIPs e espera dois pods gravarem `done`. Na tela: `ready=0`, `ready=2`, `ready=0`. Se um consumidor sumir antes de gravar `done`, confira `scaleDown.stabilizationWindowSeconds: 60` no HPA; não apague jobs em execução para fabricar a volta a zero. [Saída medida e limites da demo](EVIDENCE/keda.md).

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

## Aula 6 — Argo CD e Argo Workflows: demonstrações curtas

```bash
bash scripts/argo-up.sh
bash scripts/argo-smoke.sh
```

Argo CD `v3.6.4`: `Argo CD API healthy`, sem Git/sync de apps. Argo Workflows `v4.1.7`: `Workflow … phase=Succeeded; output: argo-workflows-local-proof: ok`. [Saída do replay](EVIDENCE/argo.md). Se faltar `kubeconform`, inclua `$HOME/.local/bin` no `PATH`. Se o Workflow falhar com `workflowtaskresults ... forbidden`, confira o RBAC namespaced de `infra/argo/executor-rbac.yaml` e a ServiceAccount `course-workflow-executor`. Sem instalação de produção nem deploy externo.
