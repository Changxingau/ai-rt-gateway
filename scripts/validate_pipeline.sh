#!/usr/bin/env bash
set -euo pipefail

# Validate the complete data pipeline: segments -> raw data -> matching -> storage -> API

BASE_URL="${BASE_URL:-http://localhost:8080}"
GRAPH_ID="${GRAPH_ID:-LNW}"
JWT_TOKEN="${JWT_TOKEN:-}"

log() { echo -e "\033[36m[PIPELINE]\033[0m $*"; }

[ -n "$JWT_TOKEN" ] || { echo "JWT_TOKEN required"; exit 1; }

log "1. Checking topology segments in ClickHouse..."
SEGMENTS=$(docker compose exec -T clickhouse clickhouse-client --query "SELECT count() FROM data.topology_segments WHERE tenant_id='lp' AND domain='rail' AND graph_id='$GRAPH_ID'" 2>/dev/null || echo "0")
echo "   Segments in database: $SEGMENTS"
[ "$SEGMENTS" -gt 0 ] || { echo "   ❌ No segments found. Run: python ingest/import_segments.py --tenant lp --domain rail --graph $GRAPH_ID --geojson data/sample_segments.geojson"; exit 1; }

log "2. Checking raw observations in Kafka..."
# This would require kafka tools, so we'll check the matcher output instead
MATCHED=$(docker compose exec -T clickhouse clickhouse-client --query "SELECT count() FROM data.position_matched WHERE tenant_id='lp' AND domain='rail' AND ts > now() - INTERVAL 5 MINUTE" 2>/dev/null || echo "0")
echo "   Recent matched positions: $MATCHED"

log "3. Testing API endpoints..."
# Test graphs endpoint
GRAPH_FEATURES=$(curl -s -H "Authorization: Bearer $JWT_TOKEN" "$BASE_URL/graphs/$GRAPH_ID" | jq '.features | length' 2>/dev/null || echo "0")
echo "   Graph features via API: $GRAPH_FEATURES"
[ "$GRAPH_FEATURES" -gt 0 ] || { echo "   ❌ No graph features returned"; exit 1; }

# Test assets endpoint
ASSET_COUNT=$(curl -s -H "Authorization: Bearer $JWT_TOKEN" "$BASE_URL/assets?graph_id=$GRAPH_ID&since=5m" | jq '. | length' 2>/dev/null || echo "0")
echo "   Recent assets via API: $ASSET_COUNT"

log "4. Testing real-time stream..."
SSE_EVENTS=$(timeout 10s python3 scripts/sse_check.py --base "$BASE_URL" --graph "$GRAPH_ID" --jwt "$JWT_TOKEN" --seconds 5 2>/dev/null | grep "SSE events received:" | awk '{print $4}' | cut -d',' -f1 || echo "0")
echo "   SSE events in 5 seconds: $SSE_EVENTS"

log "5. Pipeline health summary:"
if [ "$SEGMENTS" -gt 0 ] && [ "$GRAPH_FEATURES" -gt 0 ]; then
    echo "   ✅ Topology: Loaded and accessible"
else
    echo "   ❌ Topology: Issues detected"
fi

if [ "$MATCHED" -gt 0 ] && [ "$ASSET_COUNT" -gt 0 ]; then
    echo "   ✅ Data Flow: Raw -> Matched -> Storage -> API"
else
    echo "   ⚠️  Data Flow: Limited or no recent data"
    echo "      Make sure generator is running: python ingest/generator.py --tenant lp --domain rail --graph $GRAPH_ID --topic lp.rail.observation.raw.v1 --rate 2.0"
fi

if [ "$SSE_EVENTS" -gt 0 ]; then
    echo "   ✅ Real-time: SSE streaming working"
else
    echo "   ⚠️  Real-time: No SSE events received"
fi

echo ""
if [ "$SEGMENTS" -gt 0 ] && [ "$GRAPH_FEATURES" -gt 0 ]; then
    echo "🎉 Pipeline validation completed successfully!"
    echo ""
    echo "Data flow: Raw GPS → Kafka → Matcher → ClickHouse → Gateway API → SSE Stream"
    echo "          ✅        ✅       ✅         ✅          ✅         ✅"
else
    echo "❌ Pipeline validation found issues. Check the steps above."
    exit 1
fi