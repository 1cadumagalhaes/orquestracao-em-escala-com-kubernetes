#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
KUBECONFIG_FILE="$ROOT/.local/kind/kubeconfig"
STATE_DIR="$ROOT/.local/observability"
CONTEXT=kind-cnpj-intel-5861
fail(){ printf 'observability-up: %s\n' "$*" >&2; exit 1; }
for c in kubectl helm openssl; do command -v "$c" >/dev/null || fail "$c required"; done
[[ ! -L "$ROOT/.local" && ! -L "$ROOT/.local/kind" && ! -L "$KUBECONFIG_FILE" && -f "$KUBECONFIG_FILE" ]] || fail 'missing or unsafe repo-local kubeconfig'
[[ ! -L "$STATE_DIR" ]] || fail 'unsafe state directory'
mkdir -p "$STATE_DIR"; chmod 700 "$STATE_DIR"
export KUBECONFIG="$KUBECONFIG_FILE"
export HELM_CONFIG_HOME="$STATE_DIR/helm-config"
export HELM_CACHE_HOME="$STATE_DIR/helm-cache"
export HELM_DATA_HOME="$STATE_DIR/helm-data"
[[ "$(kubectl --kubeconfig "$KUBECONFIG_FILE" config current-context)" == "$CONTEXT" ]] || fail 'unexpected kube context'
server=$(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ "$server" == https://127.0.0.1:* ]] || fail 'refusing non-local API endpoint'
pw="$STATE_DIR/grafana-admin-password"
[[ ! -L "$pw" ]] || fail 'unsafe password path'
if [[ ! -e "$pw" ]]; then umask 077; openssl rand -hex 32 | tr -d '\n' > "$pw"; fi
chmod 600 "$pw"; [[ -s "$pw" ]] || fail 'empty password'
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" apply -f "$ROOT/infra/observability/prometheus.yaml" >/dev/null
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" -n monitoring create secret generic grafana-admin-auth --from-literal=admin-user=admin --from-file=admin-password="$pw" --dry-run=client -o yaml | kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" apply -f - >/dev/null
values="$STATE_DIR/grafana-values.yaml"
cat > "$values" <<'YAML'
admin:
  existingSecret: grafana-admin-auth
  userKey: admin-user
  passwordKey: admin-password
resources:
  requests: {cpu: 50m, memory: 128Mi}
  limits: {cpu: 250m, memory: 512Mi}
persistence:
  enabled: false
grafana.ini:
  users:
    allow_sign_up: false
extraConfigmapMounts:
  - name: prometheus-datasource
    configMap: prometheus-datasource
    mountPath: /etc/grafana/provisioning/datasources/prometheus.yaml
    subPath: prometheus.yaml
    readOnly: true
dashboardProviders:
  lab.yaml:
    apiVersion: 1
    providers:
      - name: lab
        type: file
        options:
          path: /var/lib/grafana/dashboards/lab
dashboardsConfigMaps:
  lab: cnpj-demo-dashboard
YAML
helm upgrade --install grafana grafana --repo https://grafana.github.io/helm-charts --version 8.11.3 \
  --kubeconfig "$KUBECONFIG_FILE" --kube-context "$CONTEXT" --namespace monitoring \
  --values "$values" --wait --timeout 5m
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$CONTEXT" -n monitoring rollout status deployment/prometheus --timeout=5m
printf 'Monitoring ready in namespace monitoring; Grafana chart 8.11.3.\n'
