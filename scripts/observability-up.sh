#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
KUBECONFIG_FILE="$ROOT/.local/kind/kubeconfig"
STATE_DIR="$ROOT/.local/observability"
EXPECTED_CONTEXT=kind-cnpj-intel-5861
MANIFEST="$ROOT/infra/observability/prometheus.yaml"

fail() { printf 'observability-up: %s\n' "$*" >&2; exit 1; }
for command in kubectl openssl; do command -v "$command" >/dev/null || fail "$command is required"; done
[[ ! -L "$ROOT/.local" && ! -L "$ROOT/.local/kind" && ! -L "$KUBECONFIG_FILE" ]] || fail 'refusing symlinked repo-local kubeconfig path'
[[ -f "$KUBECONFIG_FILE" ]] || fail "missing repo-local kubeconfig: $KUBECONFIG_FILE"
[[ -f "$MANIFEST" ]] || fail "missing manifest: $MANIFEST"
[[ ! -L "$STATE_DIR" ]] || fail "refusing symlinked state directory: $STATE_DIR"
mkdir -p -- "$STATE_DIR"
chmod 700 "$STATE_DIR"
export KUBECONFIG="$KUBECONFIG_FILE"
context=$(kubectl --kubeconfig "$KUBECONFIG_FILE" config current-context) || fail 'cannot read repo-local kubeconfig context'
[[ "$context" == "$EXPECTED_CONTEXT" ]] || fail "refusing context '$context'; expected '$EXPECTED_CONTEXT'"
server=$(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ "$server" == https://127.0.0.1:* ]] || fail 'refusing non-local API endpoint'

password_file="$STATE_DIR/grafana-admin-password"
[[ ! -L "$password_file" ]] || fail 'refusing symlinked Grafana password file'
if [[ ! -e "$password_file" ]]; then
  umask 077
  openssl rand -hex 32 | tr -d '\n' > "$password_file"
fi
[[ -f "$password_file" && ! -L "$password_file" ]] || fail 'Grafana password path is not a regular file'
chmod 600 "$password_file"
[[ -s "$password_file" ]] || fail 'Grafana password file is empty'

kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" create namespace observability \
  --dry-run=client -o yaml | kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" apply -f - >/dev/null
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" \
  -n observability create secret generic grafana-admin-auth \
  --from-file=password="$password_file" --dry-run=client -o yaml |
  kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" apply -f - >/dev/null
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" apply -f "$MANIFEST" >/dev/null
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" -n observability \
  rollout status deployment/prometheus --timeout=5m
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" -n observability \
  rollout status deployment/grafana --timeout=5m
printf 'Observability is ready in namespace observability. Verify with scripts/observability-smoke.sh.\n'
