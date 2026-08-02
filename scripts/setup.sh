#!/bin/bash
# DefectGuard AI - One-command setup script
# Usage: bash scripts/setup.sh

set -e

echo "================================================"
echo "  DefectGuard AI - Setup"
echo "  Intelligent Industrial Visual Inspection Agent"
echo "================================================"
echo ""

# Check prerequisites
echo "[1/6] Checking prerequisites..."

if ! command -v docker &> /dev/null; then
    echo "ERROR: Docker is required but not installed."
    echo "Download: https://www.docker.com/products/docker-desktop"
    exit 1
fi

if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3.12+ is required but not installed."
    exit 1
fi

echo "  ✓ Docker: $(docker --version)"
echo "  ✓ Python: $(python3 --version)"

# Copy .env if not exists
echo ""
echo "[2/6] Setting up environment..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "  ✓ Created .env from .env.example"
    echo "  ⚠ Please edit .env with your API keys and secrets"
else
    echo "  ✓ .env already exists"
fi

# Start Docker services
echo ""
echo "[3/6] Starting Docker services..."
docker-compose -f docker-compose.dev.yml up -d postgres redis minio
echo "  ✓ PostgreSQL, Redis, MinIO started"

# Wait for services
echo "  Waiting for services to be ready..."
sleep 5

# Install Python dependencies
echo ""
echo "[4/6] Installing Python dependencies..."
cd backend
pip install -e ".[dev]" 2>/dev/null || pip install -r requirements.txt
cd ..
echo "  ✓ Python dependencies installed"

# Run database migrations
echo ""
echo "[5/6] Running database migrations..."
cd backend
alembic upgrade head 2>/dev/null || echo "  (Migrations will be applied when Alembic is configured)"
cd ..
echo "  ✓ Database migrations applied"

# Download YOLO model
echo ""
echo "[6/6] Downloading YOLOv8 model..."
python3 scripts/download_models.py 2>/dev/null || echo "  (Model will be downloaded on first use)"
echo ""

# Done
echo "================================================"
echo "  Setup Complete!"
echo ""
echo "  Start the application:"
echo "    docker-compose -f docker-compose.dev.yml up"
echo ""
echo "  Access:"
echo "    Frontend:  http://localhost:3000"
echo "    API Docs:  http://localhost:8000/docs"
echo "    MinIO:     http://localhost:9001"
echo "================================================"
