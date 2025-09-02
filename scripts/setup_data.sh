#!/usr/bin/env bash
set -euo pipefail

# Setup sample data for AI Realtime Data Gateway

GRAPH_ID="${GRAPH_ID:-LNW}"
TENANT_ID="${TENANT_ID:-lp}"
DOMAIN="${DOMAIN:-rail}"

log() { echo -e "\033[36m[SETUP]\033[0m $*"; }

log "Setting up sample data for tenant=$TENANT_ID, domain=$DOMAIN, graph=$GRAPH_ID"

# Create data directory
mkdir -p data

# Create sample GeoJSON segments
log "Creating sample topology segments..."
python ingest/import_segments.py --create-sample data/sample_segments.geojson

# Import segments into ClickHouse
log "Importing segments into ClickHouse..."
python ingest/import_segments.py \
  --tenant "$TENANT_ID" \
  --domain "$DOMAIN" \
  --graph "$GRAPH_ID" \
  --geojson data/sample_segments.geojson

# Verify import
log "Verifying import..."
SEGMENTS=$(docker compose exec -T clickhouse clickhouse-client --query "SELECT count() FROM data.topology_segments WHERE tenant_id='$TENANT_ID' AND domain='$DOMAIN' AND graph_id='$GRAPH_ID'" 2>/dev/null || echo "0")

if [ "$SEGMENTS" -gt 0 ]; then
    log "✅ Successfully imported $SEGMENTS segments"
    echo ""
    echo "Next steps:"
    echo "1. Start data generator:"
    echo "   python ingest/generator.py --tenant $TENANT_ID --domain $DOMAIN --graph $GRAPH_ID --topic $TENANT_ID.$DOMAIN.observation.raw.v1 --rate 2.0 &"
    echo ""
    echo "2. Run tests:"
    echo "   bash scripts/run_all_tests.sh"
else
    log "❌ Failed to import segments. Check ClickHouse connection."
    exit 1
fi