#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
KCFG="$ROOT/.local/kind/kubeconfig"; STATE="$ROOT/.local/observability"; CONTEXT=kind-cnpj-intel-5861
PROM=http://127.0.0.1:19090; GRAF=http://127.0.0.1:13000; EXPECTED=${1:-384}
fail(){ printf 'observability-smoke: %s\n' "$*" >&2; exit 1; }
for c in kubectl curl python3; do command -v "$c" >/dev/null || fail "$c required"; done
[[ -f "$KCFG" && ! -L "$KCFG" && ! -L "$ROOT/.local" && ! -L "$ROOT/.local/kind" && ! -L "$STATE" ]] || fail 'missing/unsafe repo kubeconfig or state path'
PW="$STATE/grafana-admin-password"; [[ -f "$PW" && ! -L "$PW" && -s "$PW" ]] || fail 'run observability-up first'
[[ "$(kubectl --kubeconfig "$KCFG" config current-context)" == "$CONTEXT" ]] || fail 'unexpected context'
server=$(kubectl --kubeconfig "$KCFG" --context "$CONTEXT" config view --minify -o jsonpath='{.clusters[0].cluster.server}'); [[ "$server" == https://127.0.0.1:* ]] || fail 'non-local API endpoint'
K=(kubectl --kubeconfig "$KCFG" --context "$CONTEXT" -n monitoring)
job="cnpj-mart-smoke-$(date +%s)"
"${K[@]}" create job "$job" --from=cronjob/cnpj-mart-statsd >/dev/null
"${K[@]}" wait --for=condition=complete "job/$job" --timeout=150s
"${K[@]}" logs "job/$job"
auth=$(mktemp "$STATE/.auth.XXXXXX"); chmod 600 "$auth"
trap 'rm -f -- "$auth"' EXIT
python3 - "$PW" "$auth" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]).read_text().strip()
if not p or any(c not in '0123456789abcdef' for c in p): raise SystemExit('invalid password file')
pathlib.Path(sys.argv[2]).write_text(f'user = "admin:{p}"\n')
PY
plog="$STATE/prometheus-port-forward.log"; glog="$STATE/grafana-port-forward.log"
kubectl --kubeconfig "$KCFG" --context "$CONTEXT" -n monitoring port-forward --address 127.0.0.1 svc/prometheus 19090:9090 >"$plog" 2>&1 & pp=$!
kubectl --kubeconfig "$KCFG" --context "$CONTEXT" -n monitoring port-forward --address 127.0.0.1 svc/grafana 13000:80 >"$glog" 2>&1 & gp=$!
cleanup(){ kill "$pp" "$gp" 2>/dev/null || true; wait "$pp" "$gp" 2>/dev/null || true; rm -f "$auth"; }; trap cleanup EXIT INT TERM
ready=0
for _ in {1..60}; do
  kill -0 "$pp" "$gp" 2>/dev/null || fail 'port-forward stopped; inspect port-forward logs'
  curl -fsS "$PROM/-/ready" >/dev/null 2>&1 && curl -fsS "$GRAF/api/health" >/dev/null 2>&1 && { ready=1; break; }
  sleep 2
done
[[ $ready == 1 ]] || fail 'services unavailable; inspect port-forward logs'
query='cnpj_pipeline_mart_estabelecimentos'; encoded=$(python3 -c 'import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))' "$query")
for _ in {1..12}; do result=$(curl -fsS "$PROM/api/v1/query?query=$encoded") && value=$(python3 -c 'import json,sys; r=json.load(sys.stdin); a=r.get("data",{}).get("result",[]); print(a[0]["value"][1] if a else "")' <<<"$result") && [[ "$value" == "$EXPECTED" ]] && break; sleep 5; done
[[ "${value:-}" == "$EXPECTED" ]] || fail "expected real mart metric $EXPECTED, got ${value:-absent}"
printf '$ GET /api/v1/query?query=%s\n%s\n' "$encoded" "$result"
curl -fsS --config "$auth" "$GRAF/api/datasources/uid/prometheus" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["type"]=="prometheus" and d["access"]=="proxy"; print("Grafana datasource authenticated: Prometheus")'
curl -fsS --config "$auth" "$GRAF/api/search?query=CNPJ%20demo" | python3 -c 'import json,sys; a=json.load(sys.stdin); assert any(x.get("uid")=="cnpj-demo" for x in a),"dashboard missing"; print("Grafana dashboard API: cnpj-demo")'
curl -fsS --config "$auth" "$GRAF/api/datasources/proxy/uid/prometheus/api/v1/query?query=$encoded" | python3 -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; assert r and r[0]["value"][1]==sys.argv[1]; print("Grafana datasource proxy: " + r[0]["value"][1])' "$value"
alert=''
for _ in {1..8}; do
  alert=$(curl -fsS "$PROM/api/v1/alerts" | python3 -c 'import json,sys; a=json.load(sys.stdin)["data"]["alerts"]; print(next((json.dumps(z) for z in a if z["labels"].get("alertname")=="CnpjDemoVolumeAcimaDoLimiar" and z["state"]=="firing"),""))')
  [[ -n "$alert" ]] && break
  sleep 5
done
[[ -n "$alert" ]] || fail 'demo rule not firing'
printf '$ GET /api/v1/alerts (firing rule)\n%s\n' "$alert"
[[ ! -L "$ROOT/.local/alerts" && ! -L "$ROOT/.local/alerts/alertas.log" ]] || fail 'unsafe alert log path'
mkdir -p "$ROOT/.local/alerts"; chmod 700 "$ROOT/.local/alerts"
printf '%s %s %s\n' "$(date -Is)" 'CnpjDemoVolumeAcimaDoLimiar firing' "value=$value threshold=300 (exercise threshold, not production)" >> "$ROOT/.local/alerts/alertas.log"
printf '$ tail -1 .local/alerts/alertas.log\n'
tail -1 "$ROOT/.local/alerts/alertas.log"
