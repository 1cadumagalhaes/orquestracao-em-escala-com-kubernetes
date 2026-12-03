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
[[ "$server" == https://127.0.0.1:* ]] || { printf 'Refusing non-local API endpoint.\n' >&2; exit 1; }
k=(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" -n cnpj-intel)

snapshot() {
  printf '\n--- %s ---\n' "$1"
  "${k[@]}" get scaledobject keda-signal-worker -o wide
  "${k[@]}" get hpa -o wide
  "${k[@]}" get hpa keda-hpa-keda-signal-worker -o jsonpath='{.spec.metrics[0].external.metric.name}{" target="}{.spec.metrics[0].external.target.averageValue}{" current="}{.status.currentMetrics[0].external.current.averageValue}{"\n"}'
}
wait_replicas() {
  local expected="$1" deadline=$((SECONDS + ${2:-120})) desired actual ready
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
db_pod="$("${k[@]}" get pods -l app.kubernetes.io/name=keda-signal-db -o jsonpath='{.items[0].metadata.name}')"
[[ -n "$db_pod" ]] || { printf 'PostgreSQL pod not found.\n' >&2; exit 1; }
cohort="$ROOT/.local/receita/git-bundle-demo-34/raw/2026-11"
empresa="$cohort/Empresas0.zip"
estab="$cohort/Estabelecimentos0.zip"
if [[ ! -f "$empresa" || ! -f "$estab" ]]; then
  cache="$ROOT/.local/receita"
  empresa="$(find "$cache" -type f -path '*/raw/2026-11/Empresas0.zip' -print -quit)"
  estab="$(find "$cache" -type f -path '*/raw/2026-11/Estabelecimentos0.zip' -print -quit)"
fi
[[ -f "$empresa" && -f "$estab" ]] || { printf 'Expected two local cohort ZIPs (or original cache fallback) not found.\n' >&2; exit 1; }
empresa_bytes="$(stat -c %s "$empresa")"
estab_bytes="$(stat -c %s "$estab")"
printf 'Input sizes: %s=%s bytes; %s=%s bytes\n' "$(basename "$empresa")" "$empresa_bytes" "$(basename "$estab")" "$estab_bytes"
psql_db() { "${k[@]}" exec "$db_pod" -- psql -U scaler -d keda_signal -v ON_ERROR_STOP=1 "$@"; }
trap 'kill "${watch_pid:-}" 2>/dev/null || true; wait "${watch_pid:-}" 2>/dev/null || true' EXIT
"${k[@]}" wait --for=condition=Ready scaledobject/keda-signal-worker --timeout=90s
wait_replicas 0
snapshot 'initial queue metric and HPA'
printf '\n$ kubectl get pods -w -l app.kubernetes.io/name=keda-signal-worker\n'
timeout 140s "${k[@]}" get pods -w -l app.kubernetes.io/name=keda-signal-worker &
watch_pid=$!
ids="$(psql_db -qAtc "INSERT INTO validation_jobs (archive_name, payload_bytes) VALUES ('$(basename "$empresa")', $empresa_bytes), ('$(basename "$estab")', $estab_bytes) RETURNING id")"
mapfile -t jobs <<<"$ids"
[[ "${#jobs[@]}" == 2 && "${jobs[0]}" =~ ^[0-9]+$ && "${jobs[1]}" =~ ^[0-9]+$ ]]
first=${jobs[0]}; second=${jobs[1]}
wait_replicas 2 90
snapshot 'queued/running jobs (expected 2 replicas)'
# Wait for both actual database work records; replicas remain needed while either job is running.
deadline=$((SECONDS + 100))
while (( SECONDS < deadline )); do
  result="$(psql_db -Atc "SELECT COUNT(*) || '|' || COUNT(DISTINCT consumer_name) FROM validation_jobs WHERE id IN ($first,$second) AND state='done' AND checksum IS NOT NULL AND finished_at IS NOT NULL")"
  [[ "$result" == '2|2' ]] && break
  sleep 2
done
[[ "${result:-}" == '2|2' ]] || { printf 'Expected 2 completed jobs from 2 distinct pods; got %s\n' "${result:-none}" >&2; psql_db -c "SELECT id,archive_name,state,consumer_name,checksum FROM validation_jobs WHERE id IN ($first,$second)"; exit 1; }
psql_db -c "SELECT id, archive_name, payload_bytes, state, consumer_name, checksum, started_at, finished_at FROM validation_jobs WHERE id IN ($first,$second) ORDER BY id"
wait_replicas 0 120
snapshot 'queue drained (expected 0 replicas)'
printf 'KEDA PostgreSQL job smoke passed: 2 real input-size validation records; distinct consumers; 0 -> 2 -> 0 ready workers.\n'
