#!/bin/bash

# AI Realtime Data Gateway - Quick Setup Script

set -e

echo "🚀 AI Realtime Data Gateway - Quick Setup"
echo "=========================================="

# Check prerequisites
echo "📋 Checking prerequisites..."

if ! command -v docker &> /dev/null; then
    echo "❌ Docker is required but not installed"
    exit 1
fi

if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is required but not installed"
    exit 1
fi

if ! command -v node &> /dev/null; then
    echo "❌ Node.js is required but not installed"
    exit 1
fi

echo "✅ Prerequisites check passed"

echo ""
echo "🔧 Setting up development environment (recommended)..."

# Start infrastructure services only
echo "Starting infrastructure services (ClickHouse + Redpanda)..."
docker compose -f docker-compose.dev.yml up -d

# Install dependencies
echo "Installing Gateway dependencies..."
cd gateway && npm install && cd ..

echo "Installing Matcher dependencies..."
cd matcher && pip install -e . && cd ..

echo "Installing Ingest tools dependencies..."
cd ingest && pip install -r requirements.txt && cd ..

echo ""
echo "📊 Waiting for services to be ready..."
sleep 15

# Check service health
echo "Checking service health..."
if curl -f http://localhost:8123/ping > /dev/null 2>&1; then
    echo "✅ ClickHouse is ready"
else
    echo "⏳ ClickHouse is still starting... (this is normal)"
fi

# Create data directory
mkdir -p data

echo ""
echo "✅ Development setup complete!"
echo ""
echo "🎯 Next steps:"
echo ""
echo "1. Start the services (in separate terminals):"
echo "   Terminal 1: cd gateway && npm run dev"
echo "   Terminal 2: cd matcher && python -m app.main"
echo ""
echo "2. Load sample data:"
echo "   python ingest/import_segments.py --create-sample data/sample_segments.geojson"
echo "   python ingest/import_segments.py --tenant lp --domain rail --graph LNW --geojson data/sample_segments.geojson"
echo ""
echo "3. Generate test data:"
echo "   python ingest/generator.py --tenant lp --domain rail --graph LNW --topic lp.rail.observation.raw.v1 --rate 2.0"
echo ""
echo "4. Test the API (get JWT from gateway logs):"
echo "   curl http://localhost:8080/healthz"
echo ""
echo "📖 Full documentation: docs/QUICKSTART.md"
echo ""
echo "🎉 Setup complete! Happy coding!"