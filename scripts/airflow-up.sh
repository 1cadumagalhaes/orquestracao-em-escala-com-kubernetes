#!/usr/bin/env bash
set -euo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KCFG="$ROOT/.local/kind/kubeconfig"
CTX=kind-cnpj-intel-5861
NS=airflow
export KUBECONFIG="$KCFG"
export HELM_CONFIG_HOME="$ROOT/.local/airflow/helm-config"
export HELM_CACHE_HOME="$ROOT/.local/airflow/helm-cache"
export HELM_DATA_HOME="$ROOT/.local/airflow/helm-data"
[[ -f "$KCFG" && ! -L "$KCFG" ]] || { echo "missing or symlinked repo kubeconfig" >&2; exit 2; }
[[ "$(kubectl config current-context)" == "$CTX" ]] || { echo "refusing unexpected kube context" >&2; exit 2; }
[[ "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" == https://127.0.0.1:* ]] || { echo "refusing non-local cluster endpoint" >&2; exit 2; }
for path in "$ROOT/.local" "$ROOT/.local/kind" "$ROOT/.local/airflow" "$ROOT/.local/airflow/secrets"; do
  [[ ! -L "$path" ]] || { echo "refusing symlinked local path: $path" >&2; exit 2; }
done
mkdir -p "$ROOT/.local/airflow/secrets"
SECRETS="$ROOT/.local/airflow/secrets"
if [[ ! -f "$SECRETS/db-password" ]]; then
  (umask 077; openssl rand -hex 24 > "$SECRETS/db-password"; openssl rand -hex 24 | tr -d '\n' > "$SECRETS/admin-password"; openssl rand -base64 32 | tr -d '\n' > "$SECRETS/fernet-key"; openssl rand -hex 32 > "$SECRETS/api-secret"; openssl rand -hex 32 > "$SECRETS/jwt-secret"; openssl rand -hex 32 > "$SECRETS/web-secret")
fi
# Values stay in protected files and are never passed as process arguments or printed.
python3 - "$SECRETS" <<'PY'
from pathlib import Path
from urllib.parse import quote_from_bytes
import sys
p = Path(sys.argv[1])
# Bitnami receives the exact Secret bytes, including openssl's final LF.
password = quote_from_bytes((p / 'db-password').read_bytes(), safe='')
(p / 'metadata-connection').write_text(
    f'postgresql+psycopg2://airflow:{password}@cnpj-intel-5861-postgresql:5432/airflow'
)
PY
kubectl --context "$CTX" get namespace "$NS" >/dev/null 2>&1 || kubectl --context "$CTX" create namespace "$NS" >/dev/null
kubectl --context "$CTX" -n "$NS" create secret generic airflow-postgresql-auth --from-file=password="$SECRETS/db-password" --from-file=postgres-password="$SECRETS/db-password" --dry-run=client -o yaml | kubectl --context "$CTX" apply -f - >/dev/null
kubectl --context "$CTX" -n "$NS" create secret generic airflow-admin-auth --from-file=password="$SECRETS/admin-password" --dry-run=client -o yaml | kubectl --context "$CTX" apply -f - >/dev/null
kubectl --context "$CTX" -n "$NS" create secret generic airflow-metadata --from-file=connection="$SECRETS/metadata-connection" --dry-run=client -o yaml | kubectl --context "$CTX" apply -f - >/dev/null
for pair in 'airflow-fernet:fernet-key' 'airflow-api-secret:api-secret-key' 'airflow-jwt-secret:jwt-secret' 'airflow-webserver-secret:webserver-secret-key'; do
  name=${pair%%:*}; key=${pair#*:}; file=${key/fernet-key/fernet-key}; file=${file/api-secret-key/api-secret}; file=${file/jwt-secret/jwt-secret}; file=${file/webserver-secret-key/web-secret}
  kubectl --context "$CTX" -n "$NS" create secret generic "$name" --from-file="$key=$SECRETS/$file" --dry-run=client -o yaml | kubectl --context "$CTX" apply -f - >/dev/null
done
helm repo add apache-airflow https://airflow.apache.org --force-update >/dev/null
helm upgrade --install cnpj-intel-5861 apache-airflow/airflow --version 1.22.0 --namespace "$NS" --kubeconfig "$KCFG" --kube-context "$CTX" --values "$ROOT/infra/airflow/values.yaml" --values "$ROOT/infra/airflow/git-bundle-values.yaml" --hide-notes --wait --wait-for-jobs --timeout 10m
kubectl --context "$CTX" -n "$NS" rollout status deployment/cnpj-intel-5861-api-server --timeout=5m
printf 'Airflow ready: http://127.0.0.1:18080 (NodePort 30080).\n'
