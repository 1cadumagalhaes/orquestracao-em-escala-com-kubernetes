#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KUBECONFIG_FILE="$ROOT/.local/kind/kubeconfig"
EXPECTED_CONTEXT="kind-cnpj-intel-5861"
if [[ ! -f "$KUBECONFIG_FILE" || -L "$KUBECONFIG_FILE" || -L "$ROOT/.local" || -L "$ROOT/.local/kind" ]]; then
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
k=(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" -n cnpj-intel)

snapshot() {
  printf '\n--- %s ---\n' "$1"
  "${k[@]}" get scaledobject keda-signal-worker -o wide
  "${k[@]}" get hpa -o wide
  "${k[@]}" get hpa keda-hpa-keda-signal-worker -o jsonpath='{.spec.metrics[0].external.metric.name}{" target="}{.spec.metrics[0].external.target.averageValue}{" current="}{.status.currentMetrics[0].external.current.averageValue}{"\n"}'
}

wait_replicas() {
  local expected="$1" timeout_seconds="${2:-120}" desired actual ready
  local deadline=$((SECONDS + timeout_seconds))
  while (( SECONDS < deadline )); do
    read -r desired actual ready < <("${k[@]}" get deployment keda-signal-worker -o jsonpath='{.spec.replicas}{" "}{.status.replicas}{" "}{.status.readyReplicas}{"\n"}')
    if [[ "$desired" == "$expected" && "${actual:-0}" == "$expected" && "${ready:-0}" == "$expected" ]]; then
      printf 'worker replicas: desired=%s actual=%s ready=%s\n' "$desired" "${actual:-0}" "${ready:-0}"
      return 0
    fi
    sleep 3
  done
  printf 'Timed out waiting for %s ready worker(s); last ready count=%s\n' "$expected" "${ready:-0}" >&2
  snapshot 'timeout state'
  return 1
}

if ! "${k[@]}" get deployment keda-signal-db >/dev/null; then
  printf 'Run scripts/keda-up.sh before this smoke test.\n' >&2
  exit 1
fi
pod="$("${k[@]}" get pods -l app.kubernetes.io/name=keda-signal-db -o jsonpath='{.items[0].metadata.name}')"
if [[ -z "$pod" ]]; then
  printf 'PostgreSQL pod not found.\n' >&2
  exit 1
fi

signal() {
  "${k[@]}" exec "$pod" -- psql -U scaler -d keda_signal -v ON_ERROR_STOP=1 -c "UPDATE scaler_signal SET active = $1" >/dev/null
  printf 'PostgreSQL active-row count: '
  "${k[@]}" exec "$pod" -- psql -U scaler -d keda_signal -v ON_ERROR_STOP=1 -Atc 'SELECT COUNT(*) FROM scaler_signal WHERE active'
}
cleanup() {
  signal false >/dev/null 2>&1 || true
  kill "${watch_pid:-}" 2>/dev/null || true
  wait "${watch_pid:-}" 2>/dev/null || true
}
trap cleanup EXIT
signal false
"${k[@]}" wait --for=condition=Ready scaledobject/keda-signal-worker --timeout=90s
wait_replicas 0
snapshot 'initial metric and HPA'
printf '\n$ kubectl get pods -w -l app.kubernetes.io/name=keda-signal-worker\n'
timeout 110s "${k[@]}" get pods -w -l app.kubernetes.io/name=keda-signal-worker &
watch_pid=$!
signal true
wait_replicas 2
snapshot 'active synthetic metric (expected 2 replicas)'
signal false
wait_replicas 0
snapshot 'quiet synthetic metric (expected 0 replicas)'
printf 'KEDA PostgreSQL metric smoke passed: 0 -> 2 -> 0 ready workers.\n'
