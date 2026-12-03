# Blocos 5–6 — Prometheus e Grafana

## Escopo atual (decisão de Cadu) — NÃO VERIFICADO

A entrega usa o namespace `monitoring` no kind local. O smoke antigo abaixo prova apenas acesso aos serviços: `up=1` não comprova a instrumentação do pipeline. Argo CD e Argo Workflows continuam com manifesto e prova curta, em [`argo.md`](argo.md).

| Componente | Réplicas | Requests | Limits | Requisitos |
|---|---:|---|---|---|
| Prometheus | 1 | 200m / 512Mi | 500m / 1Gi | Retenção 6h, `emptyDir`; sem Alertmanager, Thanos ou remote write |
| Grafana | 1 | 50m / 128Mi | 250m / 512Mi | Senha local gerada por `openssl rand`, chart referenciando `admin.existingSecret` |
| **Total adicional** | | **250m / 640Mi** | **750m / 1536Mi** | 640 MiB = 0,625 GiB; não inclui Airflow ou KEDA |

Com os números de referência de Airflow (2,5 vCPU, 5–6 GiB) e KEDA (~0,1 vCPU, ~0,2 GiB), o total planejado é **~2,85 vCPU / ~5,8–6,8 GiB de requests**. Isso não mede uso real nem capacidade livre. Não instalar `node-exporter` nem `kube-state-metrics` se o exporter do Airflow bastar; se houver corte de custo, remover `node-exporter` antes de reduzir a retenção.

**Métrica planejada: `cnpj_pipeline_mart_estabelecimentos`.** Gauge da soma de `estabelecimentos` do mart concluído **pelo DAG**, não da contagem de grupos. Exibir a competência e o último resultado, sem etiquetas de CNPJ, pod ou run ID. Preferir reaproveitar o StatsD Exporter existente no Airflow para evitar um deployment extra. Ainda faltam a emissão pela task final, o mapeamento/scrape e a captura do painel.

Preflight somente leitura no contexto local (não prova emissão nem scrape):

```text
$ kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow get svc cnpj-intel-5861-statsd -o "custom-columns=NAME:.metadata.name,PORTS:.spec.ports[*].port,PROTOCOLS:.spec.ports[*].protocol"
NAME                     PORTS       PROTOCOLS
cnpj-intel-5861-statsd   9125,9102   UDP,TCP

$ kubectl --kubeconfig "$PWD/.local/kind/kubeconfig" --context kind-cnpj-intel-5861 -n airflow get deploy cnpj-intel-5861-statsd -o "custom-columns=NAME:.metadata.name,READY:.status.readyReplicas,IMAGE:.spec.template.spec.containers[0].image"
NAME                     READY   IMAGE
cnpj-intel-5861-statsd   1       quay.io/prometheus/statsd-exporter:v0.29.0
```

**Critério de aceite:** pods Prometheus e Grafana `Running` em `monitoring`; após um run real, `/api/v1/query` retorna o gauge e a contagem reconcilia com o Parquet produzido pelo DAG; um painel Stat mostra o número e a competência, com frame no repo. Sem a série, o painel deve mostrar ausência de dados, não zero.

## Smoke histórico — VERIFICADO (não satisfaz o escopo atual)

Rollout local e mesma série `up=1` consultada diretamente e via datasource real do Grafana.

```text
$ bash scripts/observability-up.sh
Waiting for deployment "prometheus" rollout to finish: 0 of 1 updated replicas are available...
deployment "prometheus" successfully rolled out
Waiting for deployment "grafana" rollout to finish: 0 of 1 updated replicas are available...
deployment "grafana" successfully rolled out
Observability is ready in namespace observability. Verify with scripts/observability-smoke.sh.
exit=0

$ bash scripts/observability-smoke.sh
Prometheus API query up: job=prometheus value=1
Grafana datasource API: uid=prometheus type=prometheus access=proxy
Grafana datasource proxy query up: job=prometheus value=1 (live Prometheus response)
exit=0

$ kubectl -n observability get deploy,pods
NAME                         READY   UP-TO-DATE   AVAILABLE   AGE
deployment.apps/grafana      1/1     1            1           28s
deployment.apps/prometheus   1/1     1            1           28s

NAME                             READY   STATUS    RESTARTS   AGE
pod/grafana-859bf4c546-d96zq     1/1     Running   0          28s
pod/prometheus-56c5955fc-skfr7   1/1     Running   0          28s
```
