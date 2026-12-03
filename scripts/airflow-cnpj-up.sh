#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KCFG="$ROOT/.local/kind/kubeconfig"
CLUSTER=cnpj-intel-5861
CTX="kind-$CLUSTER"
NS=airflow
IMAGE=cnpj-intel-airflow:3.1.8
export KUBECONFIG="$KCFG"
export HELM_CONFIG_HOME="$ROOT/.local/airflow/helm-config"
export HELM_CACHE_HOME="$ROOT/.local/airflow/helm-cache"
export HELM_DATA_HOME="$ROOT/.local/airflow/helm-data"
[[ -f "$KCFG" && ! -L "$KCFG" ]] || { echo "missing or symlinked repo kubeconfig" >&2; exit 2; }
[[ "$(kubectl config current-context)" == "$CTX" ]] || { echo "refusing unexpected kube context" >&2; exit 2; }
[[ "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" == https://127.0.0.1:* ]] || { echo "refusing non-local cluster endpoint" >&2; exit 2; }
# Task pods are pinned to this worker and share its persistent host directory.
docker exec "${CLUSTER}-worker" test -d /opt/course/cnpj-data || {
  echo "missing /opt/course/cnpj-data on ${CLUSTER}-worker; provision and seed the demo cache first" >&2
  exit 2
}
docker build --platform linux/amd64 --tag "$IMAGE" "$ROOT"
kind load docker-image "$IMAGE" --name "$CLUSTER"
helm repo add apache-airflow https://airflow.apache.org --force-update >/dev/null
helm upgrade --install cnpj-intel-5861 apache-airflow/airflow --version 1.20.0 \
  --namespace "$NS" --kubeconfig "$KCFG" --kube-context "$CTX" \
  --values "$ROOT/infra/airflow/values.yaml" \
  --values "$ROOT/infra/airflow/git-bundle-values.yaml" --hide-notes --wait --wait-for-jobs --timeout 10m
kubectl --context "$CTX" -n "$NS" rollout status deployment/cnpj-intel-5861-dag-processor --timeout=5m
printf 'CNPJ DAG ready; open cnpj_market and trigger with month + mode. Image: %s\n' "$IMAGE"
