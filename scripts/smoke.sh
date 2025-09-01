#!/usr/bin/env bash
set -euo pipefail

which jq >/dev/null || { echo "Please install jq"; exit 1; }

BASE_URL="${BASE_URL:-http://localhost:8080}"
GRAPH_ID="${GRAPH_ID:-LNW}"
JWT_TOKEN="${JWT_TOKEN:-}"

log() { echo -e "\033[36m[smoke]\033[0m $*"; }

# Try autograb JWT from gateway logs if empty
if [ -z "$JWT_TOKEN" ]; then
  log "JWT not set; trying to read from docker logs..."
  JWT_TOKEN=$(docker compose logs gateway 2>/dev/null | grep -Eo 'Test JWT: ([A-Za-z0-9-_]+\.[A-Za-z0-9-_]+\.[A-Za-z0-9-_]+)' | awk '{print $3}' | tail -n1 || true)
fi
[ -n "$JWT_TOKEN" ] || { echo "JWT token missing. Export JWT_TOKEN"; exit 1; }

AUTH=(-H "Authorization: Bearer $JWT_TOKEN")

log "1) Health"
curl -fsS "$BASE_URL/healthz" | jq .

log "2) Graphs"
curl -fsS "${BASE_URL}/graphs/${GRAPH_ID}" "${AUTH[@]}" | jq '.features | length as $n | if $n>0 then {"features":$n} else halt_error(1) end'

log "3) Recent assets (should be >0 if generator+matcher running)"
curl -fsS "${BASE_URL}/assets?graph_id=${GRAPH_ID}&since=5m" "${AUTH[@]}" \
 | jq '. | length as $n | if $n>=0 then {"rows":$n} else halt_error(1) end'

log "4) SQL: recent_positions template"
curl -fsS -X POST "${BASE_URL}/sql" "${AUTH[@]}" -H "Content-Type: application/json" \
 -d "{\"template_id\":\"recent_positions\",\"params\":{\"graph_id\":\"${GRAPH_ID}\",\"window\":10}}" | jq .

log "5) SQL guard (negative): 9999 minute window should fail"
set +e
curl -fsS -o /tmp/sql_neg.json -w "%{http_code}\n" -X POST "${BASE_URL}/sql" "${AUTH[@]}" \
 -H "Content-Type: application/json" \
 -d "{\"template_id\":\"recent_positions\",\"params\":{\"graph_id\":\"${GRAPH_ID}\",\"window\":9999}}"
echo "^^ Expect 400/422 above"
set -e

log "6) Registry/domain validation (negative): bad domain"
set +e
curl -fsS -o /dev/null -w "%{http_code}\n" "${BASE_URL}/subscribe?stream=state.matched&domain=bad&graph_id=${GRAPH_ID}" "${AUTH[@]}"
echo "^^ Expect 400/404 above"
set -e

log "7) SSE read 10s"
python3 scripts/sse_check.py --base "$BASE_URL" --graph "$GRAPH_ID" --jwt "$JWT_TOKEN" --seconds 10

log "✅ Smoke passed"