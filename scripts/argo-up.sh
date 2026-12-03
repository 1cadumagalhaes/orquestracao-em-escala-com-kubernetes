#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
CLUSTER=cnpj-intel-5861
CONTEXT=kind-cnpj-intel-5861
STATE_DIR="$ROOT/.local/argo"
CACHE="$STATE_DIR/cache"
KUBECONFIG_FILE="$ROOT/.local/kind/kubeconfig"
ARGOCD_VERSION=v3.6.4
ARGOCD_SHA256=e26d1a14dac27b38af2929a6936954da00f00d4b9721acae37d2fd1c59b2f88d
WORKFLOWS_VERSION=v4.1.7
WORKFLOWS_RENDERED_SHA256=a29220c9a1b397d1f094770dbb55c6135a521d3f032eba04650bbece766cbd31
ARGOCD_MANIFEST="$CACHE/argocd-${ARGOCD_VERSION}-install.yaml"
WORKFLOWS_MANIFEST="$CACHE/workflows-${WORKFLOWS_VERSION}-namespace-install.yaml"
SCHEMA_DIR="$CACHE/schemas"

fail() {
  printf 'argo-up: %s\n' "$*" >&2
  exit 1
}

for cmd in curl sha256sum kubectl kubeconform python3 kind; do
  command -v "$cmd" >/dev/null || fail "$cmd is required"
done
python3 -c 'import yaml' >/dev/null 2>&1 || fail 'python3 PyYAML is required to extract the pinned Workflow CRD schema'
[[ ! -L "$ROOT/.local" ]] || fail "refusing symlinked local state parent: $ROOT/.local"
[[ ! -L "$ROOT/.local/kind" ]] || fail 'refusing symlinked kind state directory'
[[ ! -L "$KUBECONFIG_FILE" && -f "$KUBECONFIG_FILE" ]] || fail "missing or symlinked repo-local kubeconfig: $KUBECONFIG_FILE"
[[ ! -L "$STATE_DIR" && ! -L "$CACHE" ]] || fail 'refusing symlinked Argo state/cache directory'
mkdir -p -- "$CACHE" "$SCHEMA_DIR"
[[ ! -L "$SCHEMA_DIR" ]] || fail 'refusing symlinked Argo schema directory'

# Fetch and verify the release-pinned Argo CD install manifest before any apply.
curl -fsSL --retry 2 \
  "https://raw.githubusercontent.com/argoproj/argo-cd/${ARGOCD_VERSION}/manifests/install.yaml" \
  -o "$ARGOCD_MANIFEST"
printf '%s  %s\n' "$ARGOCD_SHA256" "$ARGOCD_MANIFEST" | sha256sum --check --status \
  || fail "Argo CD ${ARGOCD_VERSION} manifest checksum mismatch"

# The upstream namespace-install kustomization is namespaced and has no ClusterRoles.
# The expected digest covers the rendered, version-pinned upstream resources and overlay.
kubectl kustomize "$ROOT/infra/argo/workflows-install" > "$WORKFLOWS_MANIFEST"
actual=$(sha256sum "$WORKFLOWS_MANIFEST" | awk '{print $1}')
[[ "$actual" == "$WORKFLOWS_RENDERED_SHA256" ]] \
  || fail "Argo Workflows ${WORKFLOWS_VERSION} rendered checksum mismatch: $actual"

# Build kubeconform's schema from the exact Workflow CRD shipped in this pinned bundle.
python3 - "$WORKFLOWS_MANIFEST" "$SCHEMA_DIR/Workflow.json" <<'PY'
import json
import pathlib
import sys
import yaml

manifest, output = map(pathlib.Path, sys.argv[1:])
crd = next(
    (item for item in yaml.safe_load_all(manifest.read_text())
     if isinstance(item, dict)
     and item.get("kind") == "CustomResourceDefinition"
     and item.get("metadata", {}).get("name") == "workflows.argoproj.io"),
    None,
)
if crd is None:
    raise SystemExit("pinned Argo Workflows bundle has no workflows.argoproj.io CRD")
version = next((item for item in crd["spec"]["versions"] if item["name"] == "v1alpha1"), None)
if version is None or not version.get("schema", {}).get("openAPIV3Schema"):
    raise SystemExit("pinned Workflow CRD has no v1alpha1 OpenAPI schema")
output.write_text(json.dumps(version["schema"]["openAPIV3Schema"], indent=2) + "\n")
PY
kubeconform -strict -kubernetes-version 1.37.0 -schema-location default \
  -schema-location "$SCHEMA_DIR/{{ .ResourceKind }}.json" \
  -summary "$ROOT/infra/argo/workflow-smoke.yaml" "$ROOT/infra/argo/executor-rbac.yaml"

# Fail closed: never consult the user's global kubeconfig or another context.
clusters=$(kind get clusters 2>/dev/null || true)
printf '%s\n' "$clusters" | grep -Fxq "$CLUSTER" || fail "kind cluster $CLUSTER is not present"
current=$(kubectl --kubeconfig "$KUBECONFIG_FILE" config current-context)
[[ "$current" == "$CONTEXT" ]] || fail "repo-local kubeconfig context is $current, expected $CONTEXT"
server=$(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ "$server" == https://127.0.0.1:* ]] || fail 'refusing non-local API endpoint'
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" get nodes -o name >/dev/null \
  || fail "cannot reach expected local context $CONTEXT"

kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" create namespace argocd \
  --dry-run=client -o yaml | kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" \
  apply --server-side -f -
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" apply --server-side \
  --force-conflicts -n argocd -f "$ARGOCD_MANIFEST"
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" create namespace argo \
  --dry-run=client -o yaml | kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" \
  apply --server-side -f -
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" apply --server-side \
  --force-conflicts -f "$WORKFLOWS_MANIFEST"
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" apply -f "$ROOT/infra/argo/executor-rbac.yaml"

kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" wait \
  --for=condition=Available deployment --all -n argocd --timeout=5m
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" rollout status \
  statefulset/argocd-application-controller -n argocd --timeout=5m
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" wait \
  --for=condition=Available deployment --all -n argo --timeout=5m
printf 'Argo CD %s and Argo Workflows %s installed and Ready in %s.\n' \
  "$ARGOCD_VERSION" "$WORKFLOWS_VERSION" "$CONTEXT"
