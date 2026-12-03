#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KUBECONFIG_FILE="$ROOT/.local/kind/kubeconfig"
EXPECTED_CONTEXT="kind-cnpj-intel-5861"
STATE_DIR="$ROOT/.local/keda"
HELM_CONFIG="$STATE_DIR/repositories.yaml"
HELM_CACHE="$STATE_DIR/cache"

if [[ ! -f "$KUBECONFIG_FILE" || -L "$KUBECONFIG_FILE" || -L "$ROOT/.local" || -L "$ROOT/.local/kind" || -L "$STATE_DIR" ]]; then
  printf 'Missing repo-local kubeconfig: %s\n' "$KUBECONFIG_FILE" >&2
  exit 1
fi
context="$(kubectl --kubeconfig "$KUBECONFIG_FILE" config current-context)"
if [[ "$context" != "$EXPECTED_CONTEXT" ]]; then
  printf 'Refusing context %s (expected %s)\n' "$context" "$EXPECTED_CONTEXT" >&2
  exit 1
fi
server=$(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ "$server" == https://127.0.0.1:* ]] || { printf 'Refusing non-local API endpoint.\n' >&2; exit 1; }
export KUBECONFIG="$KUBECONFIG_FILE"
if [[ ! -s "$ROOT/.local/fundamentals/token" ]]; then
  printf 'Run scripts/fundamentals-up.sh first; local secret file is missing.\n' >&2
  exit 1
fi

mkdir -p "$STATE_DIR" "$HELM_CACHE"
chmod 700 "$STATE_DIR"
password_file="$STATE_DIR/postgres-password"
if [[ ! -s "$password_file" ]]; then
  umask 077
  openssl rand -hex 32 > "$password_file"
fi
chmod 600 "$password_file"

helm --repository-config "$HELM_CONFIG" --repository-cache "$HELM_CACHE" repo add --force-update kedacore https://kedacore.github.io/charts >/dev/null
helm --repository-config "$HELM_CONFIG" --repository-cache "$HELM_CACHE" upgrade --install keda kedacore/keda \
  --kubeconfig "$KUBECONFIG_FILE" --kube-context "$EXPECTED_CONTEXT" \
  --version 2.17.2 --namespace keda --create-namespace --wait --timeout 5m \
  --values "$ROOT/infra/keda/values.yaml"
kubectl --kubeconfig "$KUBECONFIG_FILE" -n keda rollout status deployment/keda-operator --timeout=180s

kubectl --kubeconfig "$KUBECONFIG_FILE" create secret generic keda-signal-db \
  --namespace cnpj-intel --from-file=password="$password_file" \
  --dry-run=client -o yaml |
  kubectl --kubeconfig "$KUBECONFIG_FILE" apply -f - >/dev/null
kubectl --kubeconfig "$KUBECONFIG_FILE" apply -f "$ROOT/infra/keda/workloads.yaml"
kubectl --kubeconfig "$KUBECONFIG_FILE" -n cnpj-intel rollout status deployment/keda-signal-db --timeout=180s
printf 'KEDA 2.17.2 and PostgreSQL-backed synthetic scaler applied to %s.\n' "$EXPECTED_CONTEXT"
