# AI Realtime Data Gateway - Test Suite

This directory contains comprehensive tests to validate all functionality of the AI Realtime Data Gateway.

## 🎯 Test Coverage

- **Startup & Health**: Container and local service health checks
- **Database Setup**: ClickHouse table creation and compatibility
- **Topology Loading**: Graph segments loaded and accessible via API
- **Data Pipeline**: Raw data → Matching → Storage → API queries
- **REST API**: All endpoints with proper authentication
- **Real-time SSE**: Server-Sent Events with throttling and resumption
- **SQL Templates**: Templated queries with safety guardrails
- **Multi-tenant Isolation**: Data isolation between tenants
- **Registry Validation**: Logical to physical resource mapping
- **Load Testing**: Performance under concurrent load
- **Negative Cases**: Error handling and security boundaries

## 📝 Database Compatibility Notes

The system uses ClickHouse 23.8 which requires some compatibility adjustments:
- JSON columns are stored as String type (experimental Object type disabled)
- DateTime values use `YYYY-MM-DD HH:MM:SS` format instead of ISO format
- H3 cells are converted from hex strings to UInt64 integers for storage

## 🚀 Quick Start

### 1. Setup Environment

```bash
# Install script dependencies
pip install -r scripts/requirements.txt

# Set environment variables (optional, will auto-detect)
export BASE_URL="http://localhost:8080"
export GRAPH_ID="LNW"
export JWT_TOKEN=""  # Will be auto-generated if empty
```

### 2. Start Services

```bash
# Option A: Development setup (recommended)
docker compose -f docker-compose.dev.yml up -d
cd gateway && npm install && NODE_ENV=development npm run dev &
cd ../matcher && pip install -e . && python -m app.main &

# Option B: Full Docker
docker compose up -d
```

### 3. Initialize Database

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
"

# Verify tables exist
docker compose exec clickhouse clickhouse-client --query "SHOW TABLES FROM data"
```

### 4. Load Sample Data

```bash
# Create data directory and sample segments
mkdir -p data
python ingest/import_segments.py --create-sample data/sample_segments.geojson

# Import segments into ClickHouse
python ingest/import_segments.py --tenant lp --domain rail --graph LNW --geojson data/sample_segments.geojson

# Start data generator
python ingest/generator.py --tenant lp --domain rail --graph LNW --topic lp.rail.observation.raw.v1 --rate 2.0 &
```

### 5. Run All Tests

```bash
# Complete test suite (recommended)
bash scripts/run_all_tests.sh

# Or run individual test suites
bash scripts/smoke.sh              # Basic functionality
bash scripts/validate_pipeline.sh  # End-to-end data flow
bash scripts/sql_negative.sh       # SQL guardrails
bash scripts/tenant_isolation.sh   # Multi-tenant security
```

## 📋 Individual Test Scripts

### Core Functionality Tests

#### `smoke.sh` - Basic Smoke Tests
Tests all core API endpoints and basic functionality:
- Health check (`/healthz`)
- Graph topology (`/graphs/{id}`)
- Asset positions (`/assets`)
- SQL templates (`/sql`)
- Registry validation
- SSE streaming (10 seconds)

```bash
bash scripts/smoke.sh
```

#### `validate_pipeline.sh` - End-to-End Pipeline
Validates the complete data flow from ingestion to API:
- Topology segments in ClickHouse
- Raw data processing
- Matched positions storage
- API data consistency
- Real-time streaming

```bash
bash scripts/validate_pipeline.sh
```

### Security & Guardrails

#### `sql_negative.sh` - SQL Security Tests
Tests SQL injection protection and parameter validation:
- Missing required parameters
- Oversized limits
- Invalid template IDs

```bash
bash scripts/sql_negative.sh
```

#### `tenant_isolation.sh` - Multi-tenant Security
Validates data isolation between tenants:
- Tenant A can see their data
- Tenant B cannot see Tenant A's data
- Cross-tenant API access blocked

```bash
# Requires tokens for different tenants
export TOKEN_LP="<tenant-lp-jwt>"
export TOKEN_ACME="<tenant-acme-jwt>"
bash scripts/tenant_isolation.sh
```

### Performance Tests

#### `k6/load_assets.js` - REST API Load Test
Tests `/assets` endpoint under concurrent load:
- 20 virtual users
- 1 minute duration
- P95 latency < 200ms

```bash
# Requires k6 installation
BASE_URL="http://localhost:8080" JWT_TOKEN="<token>" k6 run k6/load_assets.js
```

#### `sse_load.js` - SSE Connection Load Test
Tests multiple concurrent SSE connections:
- Configurable connection count
- Message throughput monitoring
- Connection stability

```bash
# Requires Node.js and eventsource package
cd gateway && npm install eventsource
BASE_URL="http://localhost:8080" JWT_TOKEN="<token>" node ../scripts/sse_load.js 100
```

### Utility Scripts

#### `sse_check.py` - SSE Event Validator
Python script to validate SSE streaming:
- Connects to SSE endpoint
- Counts events received
- Tests Last-Event-ID resumption
- Validates event format

```bash
python3 scripts/sse_check.py --base "http://localhost:8080" --graph "LNW" --jwt "<token>" --seconds 10
```

## 🔧 Prerequisites

### Required Tools
- `curl` - HTTP requests
- `jq` - JSON processing
- `python3` - SSE testing scripts
- `docker` & `docker-compose` - Container management

### Optional Tools
- `k6` - Load testing (install from https://k6.io/)
- `node` - SSE load testing
- `clickhouse-client` - Direct database queries

### Python Dependencies
```bash
pip install requests  # For sse_check.py
```

### Node.js Dependencies
```bash
cd gateway && npm install eventsource  # For sse_load.js
```

## 🎯 Expected Results

### Successful Test Run
```
🚀 AI Realtime Data Gateway - Complete Test Suite
==================================================
[TEST] Checking prerequisites...
[PASS] JWT token obtained
[TEST] Running basic smoke tests...
[PASS] Smoke tests passed
[TEST] Testing SQL guardrails...
[PASS] SQL guardrails working
[TEST] Testing tenant isolation...
[PASS] Tenant isolation verified
[TEST] Running load test with k6...
[PASS] Load test passed
🎉 All core tests completed successfully!
```

### Common Issues & Solutions

#### "No SSE events received"
- Ensure data generator is running: `python ingest/generator.py ...`
- Check matcher service is processing: `curl http://localhost:8000/metrics`
- Verify Kafka topics exist: `docker compose exec redpanda rpk topic list`

#### "No segments found"
- Import topology data: `python ingest/import_segments.py --create-sample ...`
- Check ClickHouse: `docker compose exec clickhouse clickhouse-client --query "SELECT count() FROM data.topology_segments"`

#### "JWT token missing"
- Check gateway logs: `docker compose logs gateway | grep JWT`
- Generate manually: `curl http://localhost:8080/api/test-token`

#### "Connection refused"
- Ensure services are running: `docker compose ps`
- Check service health: `curl http://localhost:8080/healthz`

## 📊 Performance Benchmarks

### Expected Performance (Development Setup)
- **REST API**: P95 < 100ms for `/assets` queries
- **SSE Streaming**: 1000+ concurrent connections per gateway instance
- **Throughput**: 10k+ events/second per matcher instance
- **Geometry Matching**: <50ms P95 latency

### Scaling Recommendations
- **Gateway**: Horizontal scaling behind load balancer
- **Matcher**: Multiple instances with Kafka consumer groups
- **ClickHouse**: Clustering for high availability
- **Kafka**: Partition topics by tenant or graph_id

## 🔍 Debugging

### View Service Logs
```bash
docker compose logs -f gateway
docker compose logs -f matcher
docker compose logs -f clickhouse
```

### Check Data in ClickHouse
```bash
docker compose exec clickhouse clickhouse-client --query "
SELECT tenant_id, domain, count() as records, max(ts) as latest
FROM data.position_matched 
GROUP BY tenant_id, domain
ORDER BY latest DESC
"
```

### Monitor Kafka Topics
```bash
docker compose exec redpanda rpk topic list
docker compose exec redpanda rpk topic consume lp.rail.state.matched.v1 --num 5
```

### Test Individual Components
```bash
# Test matcher health
curl http://localhost:8000/healthz

# Test ClickHouse directly
curl "http://localhost:8123/?query=SELECT version()"

# Test Kafka connectivity
docker compose exec redpanda rpk cluster info
```