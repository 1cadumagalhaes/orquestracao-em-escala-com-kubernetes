#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KUBECONFIG_FILE="$ROOT/.local/kind/kubeconfig"
EXPECTED_CONTEXT="kind-cnpj-intel-5861"
SECRET_DIR="$ROOT/.local/fundamentals"

if [[ ! -f "$KUBECONFIG_FILE" || -L "$KUBECONFIG_FILE" || -L "$ROOT/.local" || -L "$ROOT/.local/kind" || -L "$SECRET_DIR" ]]; then
  printf 'Missing repo-local kubeconfig: %s\n' "$KUBECONFIG_FILE" >&2
  exit 1
fi
context="$(kubectl --kubeconfig "$KUBECONFIG_FILE" config current-context)"
if [[ "$context" != "$EXPECTED_CONTEXT" ]]; then
  printf 'Refusing context %s (expected %s)\n' "$context" "$EXPECTED_CONTEXT" >&2
  exit 1
fi

server=$(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ "$server" == https://127.0.0.1:* ]] || { printf 'Refusing non-local API endpoint.
' >&2; exit 1; }
mkdir -p "$SECRET_DIR"
chmod 700 "$SECRET_DIR"
secret_file="$SECRET_DIR/token"
if [[ ! -s "$secret_file" ]]; then
  umask 077
  openssl rand -hex 32 > "$secret_file"
fi
chmod 600 "$secret_file"

kubectl --kubeconfig "$KUBECONFIG_FILE" apply -f "$ROOT/infra/fundamentals/namespace.yaml"
kubectl --kubeconfig "$KUBECONFIG_FILE" create secret generic fundamentals-secret \
  --namespace cnpj-intel --from-file=token="$secret_file" \
  --dry-run=client -o yaml |
  kubectl --kubeconfig "$KUBECONFIG_FILE" apply -f - >/dev/null
printf 'Fundamentals applied to %s; generated secret remains local and private.\n' "$EXPECTED_CONTEXT"
