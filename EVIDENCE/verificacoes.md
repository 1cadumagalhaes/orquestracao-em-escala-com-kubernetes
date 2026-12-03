# Verificações finais do laboratório

**VERIFICADO** no desktop linux/amd64. O config de kind é validado pelo próprio `kind create cluster`; os dois `values.yaml` são entradas do Helm e a `kustomization.yaml` é entrada do Kustomize, por isso seu resultado é validado após render. A definição estrutural de CRD usa o OpenAPI oficial do Kubernetes 1.37.0 quando a coleção padrão de schemas do kubeconform não a oferece. Nenhum recurso foi pulado.

## Estrutura e lint

```text
$ kubeconform base + KEDA + Workflow/manifests (CRD schemas, no ignore)
Summary: 25 resources found in 5 files - Valid: 25, Invalid: 0, Errors: 0, Skipped: 0
exit=0

$ helm template airflow (1.20.0) | kubeconform
Summary: 28 resources found parsing stdin - Valid: 28, Invalid: 0, Errors: 0, Skipped: 0
exit=0

$ curl Kubernetes v1.37.0 CRD OpenAPI v3 | jq > .local/schema-overrides/customresourcedefinition.json
exit=0

$ helm template keda keda --repo https://kedacore.github.io/charts --version 2.17.2 --namespace keda -f infra/keda/values.yaml --kube-version 1.37.0 --include-crds | kubeconform ...
Summary: 29 resources found parsing stdin - Valid: 29, Invalid: 0, Errors: 0, Skipped: 0
exit=0

$ kubeconform ... .local/argo/cache/argocd-v3.6.4-install.yaml .local/argo/cache/workflows-v4.1.7-namespace-install.yaml
Summary: 79 resources found in 2 files - Valid: 79, Invalid: 0, Errors: 0, Skipped: 0
exit=0

$ kind config raw kind/apiVersion and placeholders
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
      - hostPath: __DAGS_PATH__
      - hostPath: __DAGS_PATH__
exit=0

$ shellcheck scripts/*.sh
exit=0

$ bash -n on every scripts/*.sh
12 files; exit=0

$ uvx --no-progress ruff@0.15.4 check dags
Downloading ruff (10.7MiB)
 Downloaded ruff
Installed 1 package in 31ms
All checks passed!
exit=0

$ uvx --no-progress ruff@0.15.4 format --check dags
1 file already formatted
exit=0
```

## Execuções no cluster recriado

```text
$ bash scripts/airflow-smoke.sh
HTTP 200
DAG run smoke-20261203010849-1: success; worker=synthetic-smoke-deterministic-result-f4llte1x; result=cnpj-intel-5861-smoke-ok
DAG run smoke-20261203010849-2: success; worker=synthetic-smoke-deterministic-result-o12snobh; result=cnpj-intel-5861-smoke-ok
exit=0

$ bash scripts/fundamentals-up.sh + keda-up.sh + keda-smoke.sh
PostgreSQL active-row count: 0
worker replicas: desired=0 actual=0 ready=0
PostgreSQL active-row count: 2
worker replicas: desired=2 actual=2 ready=2
PostgreSQL active-row count: 0
worker replicas: desired=0 actual=0 ready=0
KEDA PostgreSQL metric smoke passed: 0 -> 2 -> 0 ready workers.
exit=0

$ bash scripts/observability-up.sh + observability-smoke.sh
Prometheus API query up: job=prometheus value=1
Grafana datasource API: uid=prometheus type=prometheus access=proxy
Grafana datasource proxy query up: job=prometheus value=1 (live Prometheus response)
exit=0

$ bash scripts/argo-up.sh + argo-smoke.sh
Argo CD API healthy (version v3.6.4); no Git repo configured and no sync performed.
Workflow argo-smoke-bc9t4 phase=Succeeded; output: argo-workflows-local-proof: ok
exit=0

$ jq -nc --rawfile password .local/airflow/secrets/admin-password '{username:"admin", $password}' | curl -sS --max-time 10 -o /dev/null -w 'HTTP %{http_code}\n' -H 'Content-Type: application/json' --data-binary @- http://127.0.0.1:18080/auth/token
HTTP 201
exit=0

$ kubectl -n observability get deployments (per container requests and Prometheus args)
grafana	100m	256Mi		data,tmp
prometheus	100m	256Mi	--storage.tsdb.retention.time=6h	data,tmp

$ kubectl -n airflow get pods -l kubernetes_executor=True
NAME                                            READY   STATUS      RESTARTS   AGE
synthetic-smoke-deterministic-result-f4llte1x   0/1     Completed   0          2m29s
synthetic-smoke-deterministic-result-o12snobh   0/1     Completed   0          87s

$ sha256sum ~/.kube/config
400f14557ff5c70cfd0ca7de39d00142321ee1ba144b6b5b52568cfedf3c3745  /home/cadu/.kube/config

$ kubectl config current-context (list only)
retize-core

$ git check-ignore <secret/kubeconfig paths>
.local/airflow/secrets/admin-password
.local/airflow/secrets/db-password
.local/fundamentals/token
.local/keda/postgres-password
.local/observability/grafana-admin-password
.local/kind/kubeconfig

$ git remote -v
```

Prometheus + Grafana: **100m + 100m = 200m** e **256Mi + 256Mi = 512 MiB (0,50 GiB)** de requests, abaixo do orçamento. Retenção Prometheus **6h**; dados em `emptyDir` não sobrevivem à recriação do pod. O digest do kind e as duas plataformas estão em `kind.md`.

## Índices de imagem e compatibilidade

`docker buildx imagetools inspect --raw <imagem> | jq -r '[.manifests[]?.platform|select(.os=="linux")|.architecture] | unique | join(",")'` nas 19 referências únicas dos pods dos seis namespaces do laboratório (containers e init containers; `OK` significa as duas arquiteturas presentes):

```text
apache/airflow:3.1.8	amd64,arm64	OK
apache/airflow@sha256:740da888bf8367e75e6db8c8cd62c4d7b4e6744cdf0e9b53bf4467458f8dadab	amd64,arm64	OK
busybox:1.37.0@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec	386,amd64,arm,arm64,ppc64le,riscv64,s390x	OK
docker.io/bitnamilegacy/postgresql@sha256:8a7826fa70627ffd2d90d60356be4e8978b051934aaf3e685bf363d550cec487	amd64,arm64	OK
docker.io/library/busybox@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec	386,amd64,arm,arm64,ppc64le,riscv64,s390x	OK
ghcr.io/dexidp/dex:v2.46.0	amd64,arm,arm64,ppc64le,s390x	OK
ghcr.io/kedacore/keda:2.17.2	amd64,arm64	OK
ghcr.io/kedacore/keda-admission-webhooks:2.17.2	amd64,arm64	OK
ghcr.io/kedacore/keda-metrics-apiserver:2.17.2	amd64,arm64	OK
grafana/grafana:11.4.0@sha256:d8ea37798ccc41061a62ab080f2676dda6bf7815558499f901bdb0f533a456fb	amd64,arm,arm64	OK
postgres:17.6-alpine@sha256:ef257d85f76e48da1c64832459b59fcaba1a4dac97bf5d7450c77753542eee94	386,amd64,arm,arm64,ppc64le,riscv64,s390x	OK
prom/prometheus:v2.55.1@sha256:2659f4c2ebb718e7695cb9b25ffa7d6be64db013daba13e05c875451cf51b0d3	amd64,arm,arm64,ppc64le,s390x	OK
public.ecr.aws/docker/library/redis:8.10.1-alpine	386,amd64,arm,arm64,ppc64le,riscv64,s390x	OK
python:3.13.7-alpine@sha256:9ba6d8cbebf0fb6546ae71f2a1c14f6ffd2fdab83af7fa5669734ef30ad48844	386,amd64,arm,arm64,ppc64le,riscv64,s390x	OK
quay.io/argoproj/argocd:v3.6.4	amd64,arm64,ppc64le,s390x	OK
quay.io/argoproj/argocli:v4.1.7	amd64,arm64	OK
quay.io/argoproj/argoexec:v4.1.7	amd64,arm64	OK
quay.io/argoproj/workflow-controller:v4.1.7	amd64,arm64	OK
quay.io/prometheus/statsd-exporter:v0.29.0	amd64,arm,arm64	OK
```

**Fora do escopo — ARM64.** O único alvo da gravação e da entrega é `linux/amd64`; os índices multiplataforma acima são verificações históricas de imagens base, não um requisito atual.
