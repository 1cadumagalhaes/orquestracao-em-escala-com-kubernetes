#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
CLUSTER=cnpj-intel-5861
CONTEXT=kind-cnpj-intel-5861
KUBECONFIG_FILE="$ROOT/.local/kind/kubeconfig"
CACHE="$ROOT/.local/argo/cache"
BUSYBOX_IMAGE=docker.io/library/busybox@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec

fail() {
  printf 'argo-smoke: %s\n' "$*" >&2
  exit 1
}

for cmd in kubectl kind curl docker python3 grep; do
  command -v "$cmd" >/dev/null || fail "$cmd is required"
done
docker buildx version >/dev/null 2>&1 || fail 'docker buildx is required to verify the pinned multi-arch image'
[[ ! -L "$ROOT/.local" && ! -L "$ROOT/.local/kind" && ! -L "$KUBECONFIG_FILE" ]] \
  || fail 'refusing symlinked repo-local kubeconfig path'
[[ -f "$KUBECONFIG_FILE" ]] || fail "missing repo-local kubeconfig: $KUBECONFIG_FILE"
[[ ! -L "$ROOT/.local/argo" && ! -L "$CACHE" ]] || fail 'refusing symlinked Argo cache path'
mkdir -p -- "$CACHE"

clusters=$(kind get clusters 2>/dev/null || true)
printf '%s\n' "$clusters" | grep -Fxq "$CLUSTER" || fail "kind cluster $CLUSTER is not present"
current=$(kubectl --kubeconfig "$KUBECONFIG_FILE" config current-context)
[[ "$current" == "$CONTEXT" ]] || fail "repo-local kubeconfig context is $current, expected $CONTEXT"
K=(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT")
server=$("${K[@]}" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ "$server" == https://127.0.0.1:* ]] || fail 'refusing non-local API endpoint'
"${K[@]}" get nodes -o name >/dev/null || fail "cannot reach expected local context $CONTEXT"
"${K[@]}" get deployment argocd-server -n argocd >/dev/null || fail 'Argo CD is not installed; run scripts/argo-up.sh'
"${K[@]}" get deployment workflow-controller -n argo >/dev/null || fail 'Argo Workflows is not installed; run scripts/argo-up.sh'
"${K[@]}" get crd workflows.argoproj.io >/dev/null || fail 'Workflow CRD is missing'

# Confirm the pinned digest is an OCI index covering this local cluster's common architectures.
docker buildx imagetools inspect --raw "$BUSYBOX_IMAGE" > "$CACHE/busybox-index.json"
python3 - "$CACHE/busybox-index.json" <<'PY'
import json
import pathlib
import sys
index = json.loads(pathlib.Path(sys.argv[1]).read_text())
platforms = {
    (item.get("platform", {}).get("os"), item.get("platform", {}).get("architecture"))
    for item in index.get("manifests", [])
}
required = {("linux", "amd64"), ("linux", "arm64")}
missing = sorted(required - platforms)
if missing:
    raise SystemExit(f"pinned BusyBox digest is not multi-arch; missing {missing}")
print("BusyBox pinned OCI index includes linux/amd64 and linux/arm64")
PY

# Check the unauthenticated UI/API health endpoints without publishing a Git repository or syncing apps.
PORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')
"${K[@]}" port-forward --address 127.0.0.1 "svc/argocd-server" "$PORT:443" -n argocd \
  > "$CACHE/argocd-port-forward.log" 2>&1 &
PF_PID=$!
cleanup() {
  kill "$PF_PID" 2>/dev/null || true
  wait "$PF_PID" 2>/dev/null || true
}
trap cleanup EXIT
health=''
for _ in $(seq 1 60); do
  if health=$(curl -ksSf --connect-timeout 2 --max-time 4 "https://127.0.0.1:$PORT/healthz?full=true" 2>/dev/null); then
    break
  fi
  kill -0 "$PF_PID" 2>/dev/null || fail 'Argo CD port-forward exited early'
  sleep 1
done
[[ -n "$health" ]] || fail 'Argo CD /healthz did not become healthy within 60s'
api_version=$(curl -ksSf --connect-timeout 2 --max-time 4 "https://127.0.0.1:$PORT/api/version" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("Version", d.get("version", "unknown")))')
printf 'Argo CD API healthy (version %s); sync demo lives in the argo-demo Application (infra/argo/demo).\n' "$api_version"
cleanup
trap - EXIT

created=$("${K[@]}" create -n argo -f "$ROOT/infra/argo/workflow-smoke.yaml" -o json)
workflow=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["metadata"]["name"])' <<<"$created")
printf 'Created Workflow %s\n' "$workflow"
deadline=$((SECONDS + 180))
phase=''
while (( SECONDS < deadline )); do
  phase=$("${K[@]}" get workflow "$workflow" -n argo -o jsonpath='{.status.phase}' 2>/dev/null || true)
  case "$phase" in
    Succeeded) break ;;
    Failed|Error) "${K[@]}" get workflow "$workflow" -n argo -o yaml >&2; fail "Workflow ended in $phase" ;;
  esac
  sleep 2
done
[[ "$phase" == Succeeded ]] || fail "Workflow did not succeed within 180s (phase=${phase:-unset})"
pod=$("${K[@]}" get pods -n argo -l "workflows.argoproj.io/workflow=$workflow" \
  -o jsonpath='{.items[0].metadata.name}')
[[ -n "$pod" ]] || fail "no pod found for succeeded Workflow $workflow"
output=$("${K[@]}" logs -n argo "$pod" -c main)
printf '%s\n' "$output" | grep -Fxq 'argo-workflows-local-proof: ok' \
  || fail 'Workflow main container did not emit the expected proof line'
printf 'Workflow %s phase=%s; output: argo-workflows-local-proof: ok\n' "$workflow" "$phase"
