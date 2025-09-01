# AI Realtime Data Gateway

**Status: MVP Complete** ✅

A production-ready, multi-tenant, AI-native realtime data gateway. UK Railway is the first domain example, but the architecture is completely domain-agnostic and supports any streaming use case.

## 🚀 Quick Start

```bash
# 1. Start the stack
docker compose up -d

# 2. Load sample data
make sample-data
make load-segments

# 3. Generate test data
make generate-data &

# 4. Test the API (get JWT from gateway logs)
export JWT_TOKEN="<token-from-logs>"
curl -H "Authorization: Bearer $JWT_TOKEN" "http://localhost:8080/graphs/LNW"
curl -N -H "Authorization: Bearer $JWT_TOKEN" "http://localhost:8080/subscribe?stream=state.matched&domain=rail&graph_id=LNW"
```

**📖 Full Guide**: [docs/QUICKSTART.md](docs/QUICKSTART.md)

## 🏗️ Architecture

```
Raw Data → Redpanda → Matcher → ClickHouse ← Gateway API
    ↓         ↓         ↓         ↓         ↓
  Ingest   Streaming  Geometry  Analytics  REST/SSE
  Tools    Events     Matching  Storage    + SQL
```

### Services
- **Gateway** (TypeScript + Fastify): REST + SSE + SQL endpoints with JWT auth
- **Matcher** (Python + FastAPI): H3-indexed geometry matching service  
- **Redpanda**: Kafka-compatible streaming platform
- **ClickHouse**: Columnar analytics database
- **Ingest Tools**: CLI utilities for data import and generation

## ✨ Key Features

### Multi-Tenant by Design
- JWT-based authentication with tenant isolation
- Row-level security in ClickHouse
- Registry-based resource mapping
- Separate Kafka topics per tenant/domain

### AI-Native Architecture
- H3 spatial indexing for sub-50ms geometry matching
- CloudEvents standard for semantic event streaming
- Pluggable AI components (schema matching, entity linkage)
- Real-time confidence scoring and quality metrics

### Production Ready
- Docker Compose stack with health checks
- Comprehensive test coverage (Vitest + pytest)
- OpenAPI specification with examples
- Graceful shutdown and error handling
- Monitoring endpoints and metrics

## 🔧 API Endpoints

### REST API
- `GET /healthz` - Health check (no auth required)
- `GET /graphs/{graph_id}` - Topology segments as GeoJSON
- `GET /assets` - Recent asset positions with filtering
- `POST /sql` - Templated SQL queries with safety guards

### Streaming API  
- `GET /subscribe` - Server-Sent Events with throttling
- Supports field projection, FPS limiting, resumption
- Real-time CloudEvents delivery

### Authentication
JWT required with `tenant_id` and `scopes` claims:
```json
{
  "tenant_id": "lp",
  "scopes": ["read", "write", "sql"]
}
```

**📖 Auth Guide**: [docs/JWT_HOWTO.md](docs/JWT_HOWTO.md)

## 🎯 Core Concepts

### Logical vs Physical Naming
- **Logical** (client-facing): `state.matched`, `event.normalized`
- **Physical** (internal): `lp.rail.state.matched.v1`
- Registry provides the mapping for governance

### CloudEvents Standard
All streaming events use CloudEvents envelope:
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

### Registry-Driven Configuration
```json
{
  "tenant": "lp",
  "domains": {
    "rail": {
      "streams": {
        "state.matched": "kafka://redpanda:9092/lp.rail.state.matched.v1"
      },
      "tables": {
        "state.matched": "ch://data.position_matched"
      }
    }
  }
}
```

## 🧪 Testing & Development

### Complete Test Suite
```bash
# Run comprehensive end-to-end tests
bash scripts/run_all_tests.sh

# Individual test suites
bash scripts/smoke.sh              # Basic functionality
bash scripts/validate_pipeline.sh  # Data flow validation
bash scripts/sql_negative.sh       # Security guardrails
bash scripts/tenant_isolation.sh   # Multi-tenant isolation

# Load testing (requires k6)
k6 run k6/load_assets.js

# SSE load testing (requires Node.js)
cd gateway && npm install eventsource
node ../scripts/sse_load.js 100
```

### Development Mode
```bash
# Run all tests
make test

# Development mode
make dev-gateway  # TypeScript with hot reload
make dev-matcher  # Python with auto-restart

# Linting and formatting
make lint
make format

# API testing
make test-api
```

**📋 Test Documentation**: [scripts/README.md](scripts/README.md)

## 📊 Success Criteria ✅

- ✅ **End-to-end functionality**: Raw data → matched events → API responses
- ✅ **Multi-tenant isolation**: Row policies enforced, separate topics
- ✅ **Registry-driven routing**: No hardcoded domain names
- ✅ **Sub-50m geometry matching**: H3 indexing with confidence scoring
- ✅ **Production quality**: Tests pass, linters clean, Docker health checks
- ✅ **Real-time streaming**: SSE with throttling and resumption
- ✅ **Security**: JWT auth, SQL injection protection, input validation

## 🚀 Production Deployment

The system is designed for cloud-native deployment:

- **Kubernetes**: Helm charts available (see `ops/` directory)
- **Monitoring**: Prometheus metrics, Grafana dashboards
- **Scaling**: Horizontal scaling for Gateway and Matcher services
- **Storage**: ClickHouse clustering, Kafka partitioning
- **Security**: TLS termination, secret management, network policies

## 📈 Performance

- **Geometry Matching**: <50ms p95 latency with H3 indexing
- **API Response**: <100ms for typical queries
- **Streaming**: 1000+ concurrent SSE connections per Gateway instance
- **Throughput**: 10k+ events/second per Matcher instance

## 🛠️ Tech Stack

| Component | Technology | Purpose |
|-----------|------------|---------|
| Gateway | Node.js 20, TypeScript, Fastify | REST/SSE API server |
| Matcher | Python 3.11, FastAPI, H3, Shapely | Geometry matching worker |
| Streaming | Redpanda (Kafka-compatible) | Event streaming platform |
| Database | ClickHouse 24.x | Analytics and time-series storage |
| Auth | JWT with configurable secrets | Multi-tenant authentication |
| Containers | Docker multi-stage builds | Minimal production images |

## 📚 Documentation

- [Quickstart Guide](docs/QUICKSTART.md) - Get running in 10 minutes
- [JWT Authentication](docs/JWT_HOWTO.md) - Security and token management  
- [OpenAPI Spec](gateway/openapi.yaml) - Complete API documentation
- [Architecture Decision Records](docs/adr/) - Design decisions and rationale

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Run tests: `make test`
4. Submit a pull request

## 📄 License

MIT License - see [LICENSE](LICENSE) file for details.
