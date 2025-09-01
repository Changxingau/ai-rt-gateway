#!/usr/bin/env bash
set -euo pipefail
[ -n "${BASE_URL:-}" ] || BASE_URL="http://localhost:8080"
[ -n "${JWT_TOKEN:-}" ] || { echo "JWT_TOKEN required"; exit 1; }
AUTH=(-H "Authorization: Bearer $JWT_TOKEN" -H "Content-Type: application/json")

echo "[neg] missing graph_id"
curl -s -o /dev/null -w "%{http_code}\n" -X POST "$BASE_URL/sql" "${AUTH[@]}" \
  -d '{"template_id":"recent_positions","params":{"window":10}}'

echo "[neg] limit too large"
curl -s -o /dev/null -w "%{http_code}\n" -X POST "$BASE_URL/sql" "${AUTH[@]}" \
  -d '{"template_id":"recent_positions","params":{"graph_id":"LNW","window":10,"limit":1000000}}'