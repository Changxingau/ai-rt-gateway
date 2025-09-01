#!/usr/bin/env bash
set -euo pipefail
BASE_URL="${BASE_URL:-http://localhost:8080}"
GRAPH_ID="${GRAPH_ID:-LNW}"
TOKEN_LP="${TOKEN_LP:-$JWT_TOKEN}"
TOKEN_ACME="${TOKEN_ACME:-}"

[ -n "$TOKEN_LP" ] || { echo "Need TOKEN_LP or JWT_TOKEN"; exit 1; }

echo "[lp] assets should have rows (if pipeline running)"
curl -fsS -H "Authorization: Bearer $TOKEN_LP" "$BASE_URL/assets?graph_id=$GRAPH_ID&since=5m" | jq 'length'

if [ -n "$TOKEN_ACME" ]; then
  echo "[acme] assets should be empty or 403"
  curl -s -o >(jq 'length? // .') -w "status=%{http_code}\n" \
    -H "Authorization: Bearer $TOKEN_ACME" "$BASE_URL/assets?graph_id=$GRAPH_ID&since=5m"
else
  echo "Set TOKEN_ACME for cross-tenant check (another JWT with tenant_id=acme)."
fi