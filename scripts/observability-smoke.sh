#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
KUBECONFIG_FILE="$ROOT/.local/kind/kubeconfig"
STATE_DIR="$ROOT/.local/observability"
EXPECTED_CONTEXT=kind-cnpj-intel-5861
PASSWORD_FILE="$STATE_DIR/grafana-admin-password"
PROM_URL=http://127.0.0.1:19090
GRAFANA_URL=http://127.0.0.1:13000

fail() { printf 'observability-smoke: %s\n' "$*" >&2; exit 1; }
for command in kubectl curl python3; do command -v "$command" >/dev/null || fail "$command is required"; done
[[ -f "$KUBECONFIG_FILE" && ! -L "$KUBECONFIG_FILE" && ! -L "$ROOT/.local" && ! -L "$ROOT/.local/kind" && ! -L "$STATE_DIR" ]] || fail "missing or unsafe repo-local kubeconfig: $KUBECONFIG_FILE"
[[ -f "$PASSWORD_FILE" && ! -L "$PASSWORD_FILE" && -s "$PASSWORD_FILE" ]] || fail 'missing local Grafana password; run scripts/observability-up.sh first'
context=$(kubectl --kubeconfig "$KUBECONFIG_FILE" config current-context) || fail 'cannot read repo-local kubeconfig context'
[[ "$context" == "$EXPECTED_CONTEXT" ]] || fail "refusing context '$context'; expected '$EXPECTED_CONTEXT'"
server=$(kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ "$server" == https://127.0.0.1:* ]] || fail 'refusing non-local API endpoint'

prom_log="$STATE_DIR/prometheus-port-forward.log"
grafana_log="$STATE_DIR/grafana-port-forward.log"
auth_config=$(mktemp "$STATE_DIR/.curl-auth.XXXXXX") || fail 'cannot create protected curl auth config'
chmod 600 "$auth_config"
cleanup() {
  [[ -z "${prom_pid:-}" ]] || kill "$prom_pid" 2>/dev/null || true
  [[ -z "${grafana_pid:-}" ]] || kill "$grafana_pid" 2>/dev/null || true
  [[ -z "${prom_pid:-}" ]] || wait "$prom_pid" 2>/dev/null || true
  [[ -z "${grafana_pid:-}" ]] || wait "$grafana_pid" 2>/dev/null || true
  rm -f -- "$auth_config"
}
trap cleanup EXIT INT TERM
python3 - "$PASSWORD_FILE" "$auth_config" <<'PY'
import pathlib, sys
password = pathlib.Path(sys.argv[1]).read_text().strip()
if not password or any(c not in "0123456789abcdef" for c in password):
    raise SystemExit("invalid local Grafana password file")
pathlib.Path(sys.argv[2]).write_text(f'user = "admin:{password}"\n')
PY
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" -n observability \
  port-forward --address 127.0.0.1 svc/prometheus 19090:9090 >"$prom_log" 2>&1 &
prom_pid=$!
kubectl --kubeconfig "$KUBECONFIG_FILE" --context "$EXPECTED_CONTEXT" -n observability \
  port-forward --address 127.0.0.1 svc/grafana 13000:3000 >"$grafana_log" 2>&1 &
grafana_pid=$!

ready=0
for _ in {1..60}; do
  if curl -fsS "$PROM_URL/-/ready" >/dev/null 2>&1 && curl -fsS "$GRAFANA_URL/api/health" >/dev/null 2>&1; then ready=1; break; fi
  kill -0 "$prom_pid" 2>/dev/null || fail "Prometheus port-forward exited; inspect $prom_log"
  kill -0 "$grafana_pid" 2>/dev/null || fail "Grafana port-forward exited; inspect $grafana_log"
  sleep 2
done
[[ "$ready" == 1 ]] || fail 'Prometheus and Grafana did not become reachable on loopback within 120s'

curl -fsS "$PROM_URL/api/v1/query?query=up" | python3 -c 'import json,sys
r=json.load(sys.stdin)
if r.get("status") != "success": raise SystemExit("Prometheus up query failed")
items=r.get("data",{}).get("result",[])
found=[x for x in items if x.get("metric",{}).get("job")=="prometheus" and x.get("value",[None,None])[1]=="1"]
if not found: raise SystemExit("Prometheus self-scrape is not up")
print("Prometheus API query up: job=prometheus value=1")'

curl -fsS --config "$auth_config" "$GRAFANA_URL/api/datasources/uid/prometheus" |
  python3 -c 'import json,sys
d=json.load(sys.stdin)
assert d.get("type")=="prometheus" and d.get("url")=="http://prometheus.observability.svc:9090" and d.get("access")=="proxy", "unexpected provisioned datasource"
print("Grafana datasource API: uid=prometheus type=prometheus access=proxy")'
curl -fsS --config "$auth_config" \
  "$GRAFANA_URL/api/datasources/proxy/uid/prometheus/api/v1/query?query=up" |
  python3 -c 'import json,sys
r=json.load(sys.stdin)
if r.get("status")!="success": raise SystemExit("Grafana Prometheus datasource proxy query failed")
items=r.get("data",{}).get("result",[])
if not any(x.get("metric",{}).get("job")=="prometheus" and x.get("value",[None,None])[1]=="1" for x in items): raise SystemExit("Grafana datasource proxy did not return live Prometheus self-scrape")
print("Grafana datasource proxy query up: job=prometheus value=1 (live Prometheus response)")'
