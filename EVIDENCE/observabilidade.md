# Blocos 5–6 — Prometheus e Grafana

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

## Escopo acordado (decisão de Cadu)

A entrega usa o namespace `monitoring` no kind local. O smoke antigo abaixo prova apenas acesso aos serviços: `up=1` não comprova a instrumentação do pipeline. Argo CD e Argo Workflows continuam com manifesto e prova curta, em [`argo.md`](argo.md).

| Componente | Réplicas | Requests | Limits | Requisitos |
|---|---:|---|---|---|
| Prometheus | 1 | 200m / 512Mi | 500m / 1Gi | Retenção 6h, `emptyDir`; sem Alertmanager, Thanos ou remote write |
| Grafana | 1 | 50m / 128Mi | 250m / 512Mi | Senha local gerada por `openssl rand`, chart referenciando `admin.existingSecret` |
| **Total adicional** | | **250m / 640Mi** | **750m / 1536Mi** | 640 MiB = 0,625 GiB; não inclui Airflow ou KEDA |

Com os números de referência de Airflow (2,5 vCPU, 5–6 GiB) e KEDA (~0,1 vCPU, ~0,2 GiB), o total planejado é **~2,85 vCPU / ~5,8–6,8 GiB de requests**. Isso não mede uso real nem capacidade livre. Não instalar `node-exporter` nem `kube-state-metrics` se o exporter do Airflow bastar; se houver corte de custo, remover `node-exporter` antes de reduzir a retenção.

**Métrica: `cnpj_pipeline_mart_estabelecimentos`.** Gauge da soma de `estabelecimentos` do mart concluído **pelo DAG**, não da contagem de grupos. Exibe a competência e o último resultado, sem etiquetas de CNPJ, pod ou run ID. O CronJob de leitura reaproveita o StatsD Exporter do Airflow, sem Deployment extra.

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

## Run real no Airflow 3.4.0 — VERIFICADO

O resultado do DAG `cnpj-git-demo-20261203025231` é o único insumo do número abaixo. O CronJob `cnpj-mart-statsd` lê o **Parquet real do mart** em hostPath read-only, calcula `SUM(estabelecimentos)` com DuckDB e publica um gauge no StatsD Exporter `v0.30.0` do chart. Não é um `up`, não é um literal 384 no exporter, e o DAG não foi alterado para emitir diretamente. Não foram instalados exporters de nó/estado, Alertmanager, Thanos ou remote write. O chart Grafana é 8.11.3 / imagem 11.6.0; arquivo local de senha criado em modo 0600, Secret existente, sem valor colado.

```text
$ bash scripts/observability-up.sh
deployment "prometheus" successfully rolled out
Monitoring ready in namespace monitoring; Grafana chart 8.11.3.
$ kubectl -n monitoring get pods
NAME                               READY   STATUS      RESTARTS   AGE
cnpj-mart-smoke-1796267313-tjf9c   0/1     Completed   0          37s
grafana-79fb444555-6bj27           1/1     Running     0          2m30s
prometheus-779cfd888d-wc8mw        1/1     Running     0          2m31s
$ monitoring deployments — requests and limits
{"name":"prometheus","replicas":1,"containers":[{"name":"prometheus","image":"prom/prometheus:v2.55.1@sha256:2659f4c2ebb718e7695cb9b25ffa7d6be64db013daba13e05c875451cf51b0d3","resources":{"limits":{"cpu":"500m","memory":"1Gi"},"requests":{"cpu":"200m","memory":"512Mi"}},"args":["--config.file=/etc/prometheus/prometheus.yml","--storage.tsdb.path=/prometheus","--storage.tsdb.retention.time=6h","--web.listen-address=0.0.0.0:9090"],"secretKeyRefs":[]}]}
{"name":"grafana","replicas":1,"containers":[{"name":"grafana","image":"docker.io/grafana/grafana:11.6.0","resources":{"limits":{"cpu":"250m","memory":"512Mi"},"requests":{"cpu":"50m","memory":"128Mi"}},"args":null,"secretKeyRefs":[{"key":"admin-user","name":"grafana-admin-auth"},{"key":"admin-password","name":"grafana-admin-auth"}]}]}
$ stat Grafana secret file (mode only)
600 .local/observability/grafana-admin-password
```

Na primeira tentativa, encaminhar `13000:3000` no **Service** Grafana falhou (`error: Service grafana does not have a service port 3000`). A correção é `13000:80` (targetPort 3000 no pod). A primeira execução já aberta não conta; o script corrigido foi disparado em outro processo e terminou com status 0.

```text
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
$ systemctl --user show monitor-smoke34 -p Result -p ExecMainStatus
Result=success
ExecMainStatus=0
```

## Aula 5.2 — VERIFICADO: alerta de exercício e destino em arquivo

O alerta Prometheus `CnpjDemoVolumeAcimaDoLimiar` usa `cnpj_pipeline_mart_estabelecimentos > 300`, com `for: 0m` e rótulo `severity=warning`. O smoke consultou `/api/v1/alerts` e só anexou a linha em `.local/alerts/alertas.log` depois de observar `firing`. O limiar serve para demonstrar o mecanismo, não para avaliar a qualidade dos dados em produção. Sem Slack ou e-mail.

## Frame real no navegador — VERIFICADO

```text
$ kubectl -n monitoring port-forward svc/grafana 13001:80
Forwarding from 127.0.0.1:13001 -> 3000
Forwarding from 127.0.0.1:13001 -> 3000
✓ Grafana
  http://127.0.0.1:13001/login
✓ Done
200
✓ Grafana
  http://127.0.0.1:13001/d/cnpj-demo/cnpj-demo?orgId=1&from=now-15m&to=now&kiosk
Estabelecimentos no mart
384
{
  "panel": [
    "Estabelecimentos no mart (2026-11)",
    "384"
  ],
  "title": "CNPJ demo - Dashboards - Grafana"
}
✓ Screenshot saved to <repo-antigo>/EVIDENCE/grafana-cnpj-384.png
EVIDENCE/grafana-cnpj-384.png: PNG image data, 1280 x 800, 8-bit/color RGB, non-interlaced

```

![Grafana: 384 estabelecimentos no mart de 2026-11](grafana-cnpj-384.png)
