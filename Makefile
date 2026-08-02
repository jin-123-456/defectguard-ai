.PHONY: dev test lint format migrate seed build clean setup

# ============================================================
# Development
# ============================================================

dev:
	docker-compose -f docker-compose.dev.yml up --build

dev-down:
	docker-compose -f docker-compose.dev.yml down

dev-logs:
	docker-compose -f docker-compose.dev.yml logs -f

# ============================================================
# Backend
# ============================================================

backend-shell:
	cd backend && poetry shell

backend-install:
	cd backend && pip install -e ".[dev]"

# ============================================================
# Database
# ============================================================

migrate:
	cd backend && alembic upgrade head

migrate-create:
	cd backend && alembic revision --autogenerate -m "$(msg)"

migrate-down:
	cd backend && alembic downgrade -1

seed:
	docker-compose exec api python scripts/seed_data.py

# ============================================================
# Testing
# ============================================================

test:
	cd backend && pytest tests/ -v --cov=app --cov-report=term-missing

test-watch:
	cd backend && ptw tests/ -- -v

# ============================================================
# Code Quality
# ============================================================

lint:
	cd backend && ruff check app/ tests/
	cd frontend && npx eslint src/

format:
	cd backend && ruff format app/ tests/
	cd frontend && npx prettier --write src/

typecheck:
	cd backend && mypy app/

# ============================================================
# Docker
# ============================================================

build:
	docker-compose build

up:
	docker-compose up -d

down:
	docker-compose down

logs:
	docker-compose logs -f

# ============================================================
# Setup
# ============================================================

setup:
	bash scripts/setup.sh

clean:
	docker-compose down -v
	rm -rf data/
	rm -rf backend/__pycache__ backend/app/**/__pycache__
	rm -rf frontend/node_modules frontend/dist
	find . -type d -name __pycache__ -exec rm -rf {} +

# ============================================================
# Frontend
# ============================================================

frontend-install:
	cd frontend && npm install

frontend-dev:
	cd frontend && npm run dev

frontend-build:
	cd frontend && npm run build
