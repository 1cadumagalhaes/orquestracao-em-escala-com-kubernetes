#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
KCFG="$ROOT/.local/kind/kubeconfig"
CTX=kind-cnpj-intel-5861
NS=airflow
release=cnpj-intel-5861
DAG=synthetic_smoke
expected=cnpj-intel-5861-smoke-ok
[[ -s "$KCFG" && ! -L "$KCFG" && ! -L "$ROOT/.local" && ! -L "$ROOT/.local/kind" ]] || exit 2
k=(kubectl --kubeconfig "$KCFG" --context "$CTX" -n "$NS")
[[ "$(kubectl --kubeconfig "$KCFG" config current-context)" == "$CTX" ]] || exit 2
[[ "$("${k[@]}" config view --minify -o jsonpath='{.clusters[0].cluster.server}')" == https://127.0.0.1:* ]] || exit 2
cli() { "${k[@]}" exec "deployment/$release-scheduler" -c scheduler -- airflow "$@"; }

printf '$ kubectl -n airflow get pods and API Server service\n'
"${k[@]}" get pods
"${k[@]}" get svc "$release-api-server"
printf '\n$ curl http://127.0.0.1:18080/\n'
curl -fsS --max-time 10 -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:18080/
for check in core:executor kubernetes_executor:delete_worker_pods; do
  printf '\n$ airflow config get-value %s %s\n' "${check%:*}" "${check#*:}"
  value=$(cli config get-value "${check%:*}" "${check#*:}" 2>/dev/null)
  printf '%s\n' "$value"
  case "$check" in
    core:executor) [[ "$value" == KubernetesExecutor ]] ;;
    *) [[ "$value" == False ]] ;;
  esac
done
printf '\n$ airflow dags list-import-errors -o json\n'
errors=$(cli dags list-import-errors -o json 2>/dev/null)
printf '%s\n' "$errors" | jq -ce 'select(length == 0)'
cli dags unpause "$DAG" 2>/dev/null
stamp=$(date -u +%Y%m%d%H%M%S)
for idx in 1 2; do
  id="smoke-$stamp-$idx"
  printf '\n$ airflow dags trigger %s --run-id %s --conf {refs_mode:synthetic}\n' "$DAG" "$id"
  cli dags trigger "$DAG" --run-id "$id" --conf '{"refs_mode":"synthetic"}' -o json 2>/dev/null |
    jq -c 'map({dag_id,run_id: (.run_id // .dag_run_id),state})'
  pod=''
  for _ in {1..60}; do
    pod=$("${k[@]}" get pod -l "dag_id=$DAG,run_id=$id" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)
    [[ -z "$pod" ]] || break
    sleep 2
  done
  [[ -n "$pod" ]] || { printf 'Worker pod did not appear for %s\n' "$id" >&2; exit 1; }
  printf '\n$ kubectl -n airflow get pod %s -o wide\n' "$pod"
  "${k[@]}" get pod "$pod" -o wide
  "${k[@]}" wait --for=jsonpath='{.status.phase}'=Succeeded "pod/$pod" --timeout=150s
  printf '\n$ kubectl -n airflow logs %s -c base (first 8 lines + return value)\n' "$pod"
  log=$("${k[@]}" logs "$pod" -c base)
  # Airflow 3.1.8 can log its execution JWT in the workload repr.
  printf '%s\n' "$log" | sed -E 's/eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/[REDACTED_JWT]/g' |
    awk 'NR<=8 || /Returned value was/'
  grep -Fq "$expected" <<<"$log"
  state=''
  for _ in {1..12}; do
    state=$(cli dags list-runs "$DAG" -o json 2>/dev/null | jq -r --arg id "$id" '.[] | select((.run_id // .dag_run_id) == $id) | .state')
    [[ "$state" != failed ]] || exit 1
    [[ "$state" != success ]] || break
    sleep 2
  done
  printf 'DAG run %s: %s; worker=%s; result=%s\n' "$id" "$state" "$pod" "$expected"
  [[ "$state" == success ]]
done
