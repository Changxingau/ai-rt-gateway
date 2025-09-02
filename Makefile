# AI Realtime Data Gateway - Development Makefile

.PHONY: help build up down logs test lint format clean

help: ## Show this help message
	@echo "AI Realtime Data Gateway - Available commands:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# Docker operations
build: ## Build all Docker images
	docker compose build

up: ## Start all services
	docker compose up -d

up-dev: ## Start only infrastructure services for development
	docker compose -f docker-compose.dev.yml up -d

down: ## Stop all services
	docker compose down

down-dev: ## Stop development services
	docker compose -f docker-compose.dev.yml down

logs: ## Show logs from all services
	docker compose logs -f

restart: ## Restart all services
	docker compose restart

# Development
dev-gateway: ## Run gateway in development mode
	cd gateway && npm run dev

dev-matcher: ## Run matcher in development mode
	cd matcher && python -m app.main

# Testing
test: ## Run all tests
	cd gateway && npm test
	cd matcher && python -m pytest

test-gateway: ## Run gateway tests only
	cd gateway && npm test

test-matcher: ## Run matcher tests only
	cd matcher && python -m pytest

test-e2e: ## Run end-to-end integration tests
	bash scripts/run_all_tests.sh

test-smoke: ## Run basic smoke tests
	bash scripts/smoke.sh

test-pipeline: ## Validate complete data pipeline
	bash scripts/validate_pipeline.sh

test-load: ## Run load tests (requires k6)
	k6 run k6/load_assets.js

# Linting and formatting
lint: ## Run linters
	cd gateway && npm run lint
	cd matcher && ruff check app/

format: ## Format code
	cd gateway && npm run format
	cd matcher && black app/ && ruff --fix app/

# Data operations
setup-data: ## Setup complete sample data (create + import)
	bash scripts/setup_data.sh

sample-data: ## Create sample GeoJSON data only
	mkdir -p data
	python ingest/import_segments.py --create-sample data/sample_segments.geojson

load-segments: ## Load sample segments into ClickHouse
	python ingest/import_segments.py --tenant lp --domain rail --graph LNW --geojson data/sample_segments.geojson

generate-data: ## Start synthetic data generator
	python ingest/generator.py --tenant lp --domain rail --graph LNW --topic lp.rail.observation.raw.v1 --rate 2.0

# API testing
test-api: ## Test API endpoints (requires running services)
	@echo "Testing health endpoint..."
	curl -f http://localhost:8080/healthz
	@echo "\nTesting with JWT (get token from gateway logs)..."
	@echo "curl -H 'Authorization: Bearer <TOKEN>' http://localhost:8080/graphs/LNW"

# Cleanup
clean: ## Clean up containers and volumes
	docker compose down -v
	docker system prune -f

clean-all: ## Clean up everything including images
	docker compose down -v --rmi all
	docker system prune -af

# Installation
install-deps: ## Install development dependencies
	cd gateway && npm install
	cd matcher && pip install -e ".[dev]"

# Database operations
db-shell: ## Connect to ClickHouse shell
	docker compose exec clickhouse clickhouse-client

db-reset: ## Reset database (WARNING: deletes all data)
	docker compose exec clickhouse clickhouse-client --query "DROP DATABASE IF EXISTS data"
	docker compose restart clickhouse

# Monitoring
status: ## Show service status
	docker compose ps
	@echo "\nService URLs:"
	@echo "Gateway API: http://localhost:8080"
	@echo "ClickHouse: http://localhost:8123"
	@echo "Redpanda Console: http://localhost:9644"
	@echo "Matcher Health: http://localhost:8000/healthz"

# Quick setup
quickstart: build up setup-data ## Complete quickstart setup
	@echo "\n✅ Quickstart complete!"
	@echo "Services are starting up... wait 30-60 seconds then run:"
	@echo "  make generate-data"
	@echo "  make test-e2e"