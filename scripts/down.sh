#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
CLUSTER=cnpj-intel-5861
STATE_DIR="$ROOT/.local/kind"
KUBECONFIG_FILE="$STATE_DIR/kubeconfig"
GENERATED_CONFIG="$STATE_DIR/cluster.yaml"
AIRFLOW_SECRET_DIR="$ROOT/.local/airflow/secrets"
FUNDAMENTALS_SECRET_DIR="$ROOT/.local/fundamentals"
KEDA_DIR="$ROOT/.local/keda"
OBSERVABILITY_DIR="$ROOT/.local/observability"
export PATH="$HOME/.local/bin:$PATH"
[[ ! -L "$ROOT/.local" ]] || { printf 'down: refusing symlinked local state parent: %s\n' "$ROOT/.local" >&2; exit 1; }
[[ ! -L "$STATE_DIR" ]] || { printf 'down: refusing symlinked state directory: %s\n' "$STATE_DIR" >&2; exit 1; }
[[ ! -L "$KUBECONFIG_FILE" ]] || { printf 'down: refusing symlinked kubeconfig: %s\n' "$KUBECONFIG_FILE" >&2; exit 1; }
for path in "$ROOT/.local/airflow" "$AIRFLOW_SECRET_DIR" "$FUNDAMENTALS_SECRET_DIR" "$KEDA_DIR" "$OBSERVABILITY_DIR"; do
  [[ ! -L "$path" ]] || { printf 'down: refusing symlinked generated-secret path: %s\n' "$path" >&2; exit 1; }
done
mkdir -p -- "$STATE_DIR"

cleanup_local_secrets() {
  rm -rf -- "$AIRFLOW_SECRET_DIR"
  rm -f -- "$FUNDAMENTALS_SECRET_DIR/token" "$KEDA_DIR/postgres-password" "$OBSERVABILITY_DIR/grafana-admin-password"
  printf 'Removed repo-local generated secrets.\n'
}
export KUBECONFIG="$KUBECONFIG_FILE"

fail() {
  printf 'down: %s\n' "$*" >&2
  exit 1
}

command -v kind >/dev/null || fail 'kind is required (install kind v0.33.0)'
clusters=$(kind get clusters)
if ! printf '%s\n' "$clusters" | grep -Fx "$CLUSTER" >/dev/null; then
  printf 'Cluster %s is absent; no deletion performed.\n' "$CLUSTER"
  rm -f -- "$KUBECONFIG_FILE" "$GENERATED_CONFIG"
  cleanup_local_secrets
  exit 0
fi

nodes=$(kind get nodes --name "$CLUSTER") || fail "cannot enumerate nodes for existing cluster $CLUSTER"
[[ "$(printf '%s\n' "$nodes" | wc -l | tr -d ' ')" == 2 ]] || fail "existing cluster $CLUSTER does not have exactly two nodes"
while IFS= read -r node; do
  [[ -n "$node" ]] || continue
  inspect=$(docker inspect "$node") || fail "cannot inspect existing node $node"
  python3 -c 'import json,os,sys
nodes=json.load(sys.stdin)
root=os.path.realpath(sys.argv[1])
for node in nodes:
    mounts=node.get("Mounts", [])
    if not any(os.path.realpath(m.get("Source", "")) == os.path.join(root,"dags") and m.get("Destination") == "/opt/course/dags" and m.get("RW") is False for m in mounts):
        raise SystemExit("node is not owned by this repo (expected read-only dags bind mount)")' "$ROOT" <<<"$inspect" || fail "existing cluster node $node is not owned by $ROOT; refusing deletion"
done <<< "$nodes"

# State the ownership target before the destructive operation.
printf 'Deleting kind cluster %s owned by project repository %s\n' "$CLUSTER" "$ROOT"
kind delete cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG_FILE"
rm -f -- "$KUBECONFIG_FILE" "$GENERATED_CONFIG"
cleanup_local_secrets
printf 'Removed repo-local kind kubeconfig and generated config only.\n'
