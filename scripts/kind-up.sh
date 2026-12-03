#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
CLUSTER=cnpj-intel-5861
STATE_DIR="$ROOT/.local/kind"
KUBECONFIG_FILE="$STATE_DIR/kubeconfig"
GENERATED_CONFIG="$STATE_DIR/cluster.yaml"
TEMPLATE="$ROOT/infra/kind/kind-config.yaml"
export PATH="$HOME/.local/bin:$PATH"

fail() {
  printf 'kind-up: %s\n' "$*" >&2
  exit 1
}

command -v kind >/dev/null || fail 'kind is required (install kind v0.33.0)'
[[ ! -L "$ROOT/.local" ]] || fail "refusing symlinked local state parent: $ROOT/.local"
[[ ! -L "$STATE_DIR" ]] || fail "refusing symlinked state directory: $STATE_DIR"
mkdir -p -- "$STATE_DIR"
[[ ! -L "$KUBECONFIG_FILE" ]] || fail "refusing symlinked kubeconfig: $KUBECONFIG_FILE"
export KUBECONFIG="$KUBECONFIG_FILE"
command -v docker >/dev/null || fail 'docker is required'
[[ -d "$ROOT/dags" ]] || fail "expected repository dags directory: $ROOT/dags"

verify_owned_cluster() {
  local nodes node inspect
  nodes=$(kind get nodes --name "$CLUSTER") || fail "cannot enumerate nodes for existing cluster $CLUSTER"
  [[ -n "$nodes" ]] || fail "cluster $CLUSTER has no nodes; refusing to reuse"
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
        raise SystemExit("node is not owned by this repo (expected read-only dags bind mount)")' "$ROOT" <<<"$inspect" || fail "existing cluster node $node is not owned by $ROOT"
  done <<< "$nodes"
}

clusters=$(kind get clusters)
if printf '%s\n' "$clusters" | grep -Fx "$CLUSTER" >/dev/null; then
  verify_owned_cluster
  printf 'Reusing verified cluster %s for %s\n' "$CLUSTER" "$ROOT"
else
  python3 - "$TEMPLATE" "$GENERATED_CONFIG" "$ROOT" <<'PY'
import json
import pathlib
import sys
source, destination, root = map(pathlib.Path, sys.argv[1:])
contents = source.read_text()
placeholder = "__DAGS_PATH__"
if contents.count(placeholder) != 2:
    raise SystemExit("expected exactly two repository dags path placeholders")
quoted = json.dumps(str(root / "dags"))
destination.write_text(contents.replace(placeholder, quoted))
PY
  kind create cluster --name "$CLUSTER" --config "$GENERATED_CONFIG" --kubeconfig "$KUBECONFIG_FILE" --wait 5m
  verify_owned_cluster
fi

kind export kubeconfig --name "$CLUSTER" --kubeconfig "$KUBECONFIG_FILE"
kubectl wait --for=condition=Ready nodes --all --timeout=5m
kubectl get nodes -o wide
ready=$(kubectl get nodes --no-headers | awk '$2 == "Ready" {count++} END {print count+0}')
[[ "$ready" == 2 ]] || fail "expected 2 Ready nodes, found $ready"
printf 'Cluster %s is Ready (2 nodes); kubeconfig: %s\n' "$CLUSTER" "$KUBECONFIG_FILE"
