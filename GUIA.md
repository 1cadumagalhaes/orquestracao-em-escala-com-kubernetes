# Guia de gravação — Alura 5861 (rascunho técnico)

Rode do diretório `/home/cadu/work/alura/5861-cnpj-intel`. Alvo: **linux/amd64**. No Apple Silicon, rode o kind via emulação ou numa máquina amd64; emulação não faz parte da prova. Nenhum passo abaixo usa o kubeconfig global. Alvo atual: kind `0.33.0` (Kubernetes `1.37.0`), Helm `>=3.19.0` (desktop `4.3.0`), chart oficial `1.22.0` com override Airflow `3.4.0`, KEDA `2.17.2`, `uv 0.13.7`, Python `3.13` (`3.13.18` na imagem oficial) e DuckDB `2.0.0`.

## 1. Do ZIP da Receita ao mart

```bash
uv sync --locked
uv run --locked cnpj-intel --root .local/receita --month 2026-11 list
uv run --locked cnpj-intel --root .local/receita --month 2026-11 silver
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline gold
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline mart
```

O inventário mostrou 23 ZIPs. Na execução do desktop, a silver bateu com a origem: **71.068.586 registros de empresas** e **74.373.417 de estabelecimentos**. A saída do gold trouxe `rows=74373417 unmatched=0 conflicts=51`; o mart trouxe `rows=551947`, a quantidade de grupos. A soma do mart conservou os `74373417` estabelecimentos e os `28654378` ativos. Essa prova histórica usa DuckDB `1.4.4`; não transfira seus tempos para `2.0.0`. Comandos e saídas completos em [EVIDENCE/pipeline.md](EVIDENCE/pipeline.md).

Para gravar sem depender da Receita, mantenha os ZIPs em `.local/receita/raw/2026-11/` e adicione `--offline` **antes** de `silver`. Se aparecer `Incomplete full source set`, confira a competência e tire `--offline` para buscar os faltantes. Se aparecer `Gold join changed row count`, confira se não está rodando uma versão anterior à correção da chave de empresa duplicada; não desative a checagem.

## 2. Airflow no kind: uma task, um pod

```bash
bash scripts/up.sh
kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" \
  --context kind-cnpj-intel-5861 -n airflow \
  port-forward svc/cnpj-intel-5861-api-server 8080:8080
```

`up.sh` usa o `HEAD` commitado para montar o espelho Git local. Se `git rev-parse --verify HEAD` falhar, falta o primeiro commit. Se o bundle não encontrar a ref, confira `tracking_ref` com `git branch --show-current`. Em um repositório remoto do aluno, configure `remote` e a Airflow Connection referida por `git_conn_id`; use um token autorizado de leitura na Connection, nunca no `repo_url` ou no Git. `rerun_with_latest_version` muda a escolha de versão em reruns; mantenha a versão do run original quando a aula precisar de reprodução exata.

Abra `http://127.0.0.1:8080/`. Esperado: `Forwarding from 127.0.0.1:8080 -> 8080` e `HTTP 200`. O serviço é `api-server`, não `webserver`. Se `8080` estiver ocupada, use `18081:8080`. Com a imagem local e `imagePullPolicy: Never`, `ErrImageNeverPull` indica tag ausente no nó: confira a igualdade dos tags em build, `kind load docker-image` e pod. Não configure registry para corrigir a demo. Os resultados de runtime da nova versão entram em [EVIDENCE/airflow-cnpj.md](EVIDENCE/airflow-cnpj.md).

## 3. KEDA: fila de demonstração PostgreSQL

```bash
bash scripts/keda-up.sh
bash scripts/keda-smoke.sh
```

O alvo é o Deployment `keda-signal-worker` do laboratório, **não** workers do Airflow KubernetesExecutor. O smoke anterior insere e remove pendências sintéticas; não é um broker externo nem prova de consumo de fila. Em `EVIDENCE/keda.md`, `COUNT(*)` e réplicas do worker fizeram `0 → 2 → 0`. Se o HPA ainda mostrar a amostra anterior, aguarde a janela de polling/cooldown que o script acompanha; confira tanto o Deployment quanto o `ScaledObject` (`READY=True`).

## 4. Prometheus e Grafana — o número produzido pelo DAG

**Pendente.** No frame, mostrar Prometheus e Grafana `Running` no namespace `monitoring`, consultar `cnpj_pipeline_mart_estabelecimentos` em `/api/v1/query` após o run e abrir o painel que mostra o mesmo número. Se o painel estiver vazio, conferir primeiro se a consulta no Prometheus retorna a série; `up=1` confirma só o scrape do alvo. O teste antigo e o orçamento atualizado estão em [EVIDENCE/observabilidade.md](EVIDENCE/observabilidade.md).

## 5. Argo CD e Argo Workflows — demonstrações curtas

```bash
bash scripts/argo-up.sh
bash scripts/argo-smoke.sh
```

O smoke anterior registrou Workflow `Succeeded` em [EVIDENCE/argo.md](EVIDENCE/argo.md). Se um controlador ainda não estiver pronto, confira o rollout no namespace correspondente antes de repetir o smoke. Sem instalação de produção nem deploy externo.
