# AI Realtime Data Gateway - Quickstart

This guide will get you up and running with the AI-native realtime data gateway in under 10 minutes.

## Prerequisites

- Docker and Docker Compose
- Python 3.11+ (for ingest tools)
- Node.js 20+ (for development)
- curl (for testing)
- jq (for JSON parsing in scripts)

## Quick Start

### Option A: Full Docker Stack

```bash
# Start all services (requires Docker build)
docker compose up -d

# Wait for services to be healthy (2-3 minutes)
docker compose ps
```

### Option B: Development Setup (Recommended)

```bash
# 1. Start only infrastructure services
docker compose -f docker-compose.dev.yml up -d

# 2. Install dependencies
cd gateway && npm install
cd ../matcher && pip install -e .
cd ../ingest && pip install -r requirements.txt
cd ../scripts && pip install -r requirements.txt

# 3. Run services locally
# cd gateway && npm run dev &
cd gateway && NODE_ENV=development npm run dev &
cd matcher && python -m app.main &
```

Services will be available at:
- Gateway API: http://localhost:8080
- ClickHouse: http://localhost:8123
- Redpanda Console: http://localhost:9644

### 2. Initialize Database

```bash
# Create ClickHouse tables (if not auto-created)
docker compose exec clickhouse clickhouse-client --query "
CREATE DATABASE IF NOT EXISTS data;

CREATE TABLE IF NOT EXISTS data.topology_segments (
    tenant_id LowCardinality(String),
    domain LowCardinality(String),
    graph_id LowCardinality(String),
    segment_id String,
    geom String,
    h3_cells Array(UInt64),
    valid_from DateTime,
    valid_to DateTime,
    attrs String
) ENGINE = ReplacingMergeTree()
ORDER BY (tenant_id, domain, graph_id, segment_id, valid_from);

CREATE TABLE IF NOT EXISTS data.position_matched (
    tenant_id LowCardinality(String),
    domain LowCardinality(String),
    asset_id String,
    ts DateTime64(3),
    lat Float64,
    lon Float64,
    speed Float32,
    heading Float32,
    graph_id LowCardinality(String),
    segment_id String,
    offset_m Float32,
    direction LowCardinality(String),
    confidence Float32,
    metrics String,
    attrs String,
    quality String
) ENGINE = MergeTree()
PARTITION BY toDate(ts)
ORDER BY (tenant_id, domain, graph_id, ts, asset_id);
"

# Verify tables were created
docker compose exec clickhouse clickhouse-client --query "SHOW TABLES FROM data"
```

### 3. Load Sample Data

```bash
# Create data directory
mkdir -p data

# Create sample topology segments
python ingest/import_segments.py --create-sample data/sample_segments.geojson

# Import segments into ClickHouse
python ingest/import_segments.py \
  --tenant lp \
  --domain rail \
  --graph LNW \
  --geojson data/sample_segments.geojson
```

### 4. Start Data Generation

```bash
# Generate synthetic train positions (in background)
python ingest/generator.py \
  --tenant lp \
  --domain rail \
  --graph LNW \
  --topic lp.rail.observation.raw.v1 \
  --rate 2.0 &
```

### 5. Test the API

```bash
# Get a test JWT token
export JWT_TOKEN=$(curl -s http://localhost:8080/api/test-token | jq -r '.token')
# Or check gateway logs: docker compose logs gateway | grep "Test JWT"

# Test health endpoint (no auth required)
curl http://localhost:8080/healthz

# Get topology segments
curl -H "Authorization: Bearer $JWT_TOKEN" \
  "http://localhost:8080/graphs/LNW"

# Get recent asset positions
curl -H "Authorization: Bearer $JWT_TOKEN" \
  "http://localhost:8080/assets?graph_id=LNW&since=5m"

# Subscribe to realtime updates (Server-Sent Events)
curl -N -H "Authorization: Bearer $JWT_TOKEN" \
  "http://localhost:8080/subscribe?stream=state.matched&domain=rail&graph_id=LNW"
```

### 6. Execute SQL Queries

```bash
# Query recent positions using templated SQL
curl -X POST \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"template_id": "recent_positions", "params": {"graph_id": "LNW", "window": 10}}' \
  http://localhost:8080/sql
```

## Architecture Overview

```
┌─────────────┐    ┌──────────────┐    ┌─────────────┐
│   Ingest    │───▶│   Redpanda   │───▶│   Matcher   │
│   Tools     │    │   (Kafka)    │    │   Service   │
└─────────────┘    └──────────────┘    └─────────────┘
                           │                    │
                           ▼                    ▼
┌─────────────┐    ┌──────────────┐    ┌─────────────┐
│   Gateway   │◀───│ ClickHouse   │◀───│  Matched    │
│   API       │    │  Database    │    │  Events     │
└─────────────┘    └──────────────┘    └─────────────┘
```

## Key Concepts

### Multi-Tenancy
- Every request requires a JWT with `tenant_id`
- Data is isolated by tenant at the database level
- Registry maps logical streams to physical resources per tenant

### Logical vs Physical Naming
- **Logical**: `state.matched`, `event.normalized` (client-facing)
- **Physical**: `lp.rail.state.matched.v1` (internal Kafka topics)
- Registry provides the mapping

### CloudEvents
All streaming events use CloudEvents format:
```json
{
  "specversion": "1.0",
  "id": "st-LNW-001-1724976000123",
  "type": "state.matched.v1",
  "source": "ai-rt-gateway",
  "time": "2025-08-30T00:00:00.123Z",
  "data": {
    "tenant_id": "lp",
    "domain": "rail",
    "asset_id": "LNW-001",
    "lat": 51.5079,
    "lon": -0.1281,
    "segment_id": "LNW-00342",
    "confidence": 0.97
  }
}
```

## API Endpoints

### REST API
- `GET /healthz` - Health check (no auth)
- `GET /graphs/{graph_id}` - Get topology as GeoJSON
- `GET /assets` - Get recent asset positions
- `POST /sql` - Execute templated SQL queries

### Streaming API
- `GET /subscribe` - Server-Sent Events stream
  - Parameters: `stream`, `domain`, `graph_id`, `fps`, `fields`
  - Supports `Last-Event-ID` for resumption

### Authentication
All endpoints (except `/healthz`) require JWT Bearer token with:
- `tenant_id`: String identifying the tenant
- `scopes`: Array of permissions (`read`, `write`, `sql`)

## Development

### Generate Test JWT
```bash
# The gateway logs a test token on startup in development mode
docker compose logs gateway | grep "Test JWT"
```

### Custom JWT
```javascript
// Node.js example
const jwt = require('jsonwebtoken');
const token = jwt.sign({
  tenant_id: 'lp',
  scopes: ['read', 'write', 'sql']
}, 'dev-secret-change-in-production');
```

### Add New Tenant
1. Create registry file: `registry/{tenant}.json`
2. Add ClickHouse roles and row policies
3. Create Kafka topics
4. Update docker-compose volumes if needed

## Troubleshooting

### Services Not Starting
```bash
# Check service health
docker compose ps

# View logs
docker compose logs gateway
docker compose logs matcher
docker compose logs clickhouse
```

### No Data in API
```bash
# Check if segments were loaded
curl -H "Authorization: Bearer $JWT_TOKEN" \
  "http://localhost:8080/graphs/LNW"

# Check if generator is running
docker compose logs | grep "Generated.*messages"

# Check ClickHouse data
curl "http://localhost:8123/?query=SELECT count() FROM data.topology_segments"
curl "http://localhost:8123/?query=SELECT count() FROM data.position_matched"
```

### Matcher Not Processing
```bash
# Check matcher health
curl http://localhost:8000/healthz

# Check matcher metrics
curl http://localhost:8000/metrics

# View matcher logs
docker compose logs matcher
```

## Next Steps

1. **Add Your Domain**: Create registry config for your use case
2. **Custom Segments**: Import your own GeoJSON topology data
3. **Real Data**: Connect your actual data sources
4. **Scale**: Add more matcher instances, partition topics
5. **Monitor**: Add Prometheus metrics, Grafana dashboards

## API Documentation

Full OpenAPI specification: [gateway/openapi.yaml](../gateway/openapi.yaml)

Interactive docs will be available at: http://localhost:8080/docs (coming soon)