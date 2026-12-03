#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KCFG="$ROOT/.local/kind/kubeconfig"
CLUSTER=cnpj-intel-5861
CTX="kind-$CLUSTER"
ORIGIN="$ROOT/.local/dag-origin/repo.git"
SHA="$(git -C "$ROOT" rev-parse --verify 'HEAD^{commit}')" || {
  echo "repository needs a committed HEAD before GitDagBundle can be seeded" >&2
  exit 2
}
[[ -d "$ROOT/dags" && ! -L "$ROOT/dags" ]] || { echo "missing physical dags directory" >&2; exit 2; }
[[ -d "$ROOT/.local" && ! -L "$ROOT/.local" && -d "$ROOT/.local/kind" && ! -L "$ROOT/.local/kind" ]] || { echo "missing or symlinked local state directory" >&2; exit 2; }
[[ -f "$KCFG" && ! -L "$KCFG" ]] || { echo "missing or symlinked repo kubeconfig" >&2; exit 2; }
[[ ! -e "$ROOT/.local/dag-origin" || ( -d "$ROOT/.local/dag-origin" && ! -L "$ROOT/.local/dag-origin" ) ]] || { echo "refusing symlinked/invalid dag-origin path" >&2; exit 2; }
[[ ! -e "$ORIGIN" || ( -d "$ORIGIN" && ! -L "$ORIGIN" ) ]] || { echo "refusing symlinked/invalid bare repo path" >&2; exit 2; }
export KUBECONFIG="$KCFG"
[[ "$(kubectl config current-context)" == "$CTX" ]] || { echo "refusing unexpected kube context" >&2; exit 2; }
[[ "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" == https://127.0.0.1:* ]] || { echo "refusing non-local cluster endpoint" >&2; exit 2; }
for node in "$CLUSTER-control-plane" "$CLUSTER-worker"; do
  source_path="$(docker inspect "$node" --format '{{range .Mounts}}{{if eq .Destination "/opt/course/dags"}}{{.Source}}{{end}}{{end}}')"
  [[ -n "$source_path" && "$(realpath "$source_path")" == "$(realpath "$ROOT/dags")" ]] || {
    echo "$node does not bind this repository's dags directory at /opt/course/dags" >&2; exit 2;
  }
done
mkdir -p "$(dirname "$ORIGIN")"
if [[ -e "$ORIGIN" ]]; then
  [[ -d "$ORIGIN" && "$(git --git-dir="$ORIGIN" rev-parse --verify 'refs/heads/master^{commit}')" == "$SHA" ]] || {
    echo "existing local bare mirror differs; refusing to overwrite: $ORIGIN" >&2; exit 2;
  }
  git --git-dir="$ORIGIN" config --remove-section remote.origin 2>/dev/null || true
  git --git-dir="$ORIGIN" pack-refs --all --prune
else
  tmp="$ORIGIN.tmp.$$"
  trap 'rm -rf "$tmp"' EXIT
  git clone --bare --no-local "$ROOT" "$tmp"
  [[ "$(git --git-dir="$tmp" rev-parse --verify 'refs/heads/master^{commit}')" == "$SHA" ]] || { echo "bare mirror SHA mismatch" >&2; exit 2; }
  git --git-dir="$tmp" pack-refs --all --prune
  [[ -f "$tmp/packed-refs" ]] || { echo "expected packed-refs missing" >&2; exit 2; }
  git --git-dir="$tmp" config --remove-section remote.origin 2>/dev/null || true
  mv "$tmp" "$ORIGIN"
  trap - EXIT
fi
for node in "$CLUSTER-control-plane" "$CLUSTER-worker"; do
  docker exec "$node" mkdir -p /opt/course/dag-origin
  if docker exec "$node" test -e /opt/course/dag-origin/repo.git; then
    [[ "$(docker exec "$node" sha256sum /opt/course/dag-origin/repo.git/HEAD | cut -d' ' -f1)" == "$(sha256sum "$ORIGIN/HEAD" | cut -d' ' -f1)" ]] || { echo "$node has different existing origin; refusing overwrite" >&2; exit 2; }
    [[ "$(docker exec "$node" sha256sum /opt/course/dag-origin/repo.git/packed-refs | cut -d' ' -f1)" == "$(sha256sum "$ORIGIN/packed-refs" | cut -d' ' -f1)" ]] || { echo "$node has different packed refs; refusing overwrite" >&2; exit 2; }
  else
    docker cp "$ORIGIN" "$node:/opt/course/dag-origin/repo.git"
  fi
  docker exec "$node" chown -R 50000:0 /opt/course/dag-origin/repo.git
  [[ "$(docker exec "$node" sha256sum /opt/course/dag-origin/repo.git/HEAD | cut -d' ' -f1)" == "$(sha256sum "$ORIGIN/HEAD" | cut -d' ' -f1)" ]] || { echo "$node HEAD bytes differ" >&2; exit 2; }
  [[ "$(docker exec "$node" sha256sum /opt/course/dag-origin/repo.git/packed-refs | cut -d' ' -f1)" == "$(sha256sum "$ORIGIN/packed-refs" | cut -d' ' -f1)" ]] || { echo "$node packed-refs bytes differ" >&2; exit 2; }
done
export HELM_CONFIG_HOME="$ROOT/.local/airflow/helm-config"
export HELM_CACHE_HOME="$ROOT/.local/airflow/helm-cache"
export HELM_DATA_HOME="$ROOT/.local/airflow/helm-data"
helm repo add apache-airflow https://airflow.apache.org --force-update >/dev/null
helm upgrade --install cnpj-intel-5861 apache-airflow/airflow --version 1.20.0 \
  --namespace airflow --kubeconfig "$KCFG" --kube-context "$CTX" \
  --values "$ROOT/infra/airflow/values.yaml" \
  --values "$ROOT/infra/airflow/git-bundle-values.yaml" --hide-notes --wait --wait-for-jobs --timeout 10m
printf 'Seeded committed GitDagBundle origin %s on both kind nodes and applied overlay.\n' "$SHA"
