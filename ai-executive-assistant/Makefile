.PHONY: help setup dev-backend dev-frontend docker-up docker-down test lint

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

setup: ## Initial setup — copy env file
	cp .env.example .env
	cd frontend && npm install
	cd backend && python3 -m venv venv && venv/bin/pip install -r requirements.txt
	@echo "✅ Setup complete! Edit .env with your API keys"

dev-backend: ## Start FastAPI development server
	@echo "Starting backend on http://localhost:8000 (loads .env from project root)"
	cd backend && venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend: ## Start React development server
	@echo "Starting frontend — default http://localhost:5173 (5174 if 5173 is busy)"
	cd frontend && npm run dev

dev: ## Start full dev environment (backend + frontend in parallel)
	@echo "Starting backend + frontend. API: http://localhost:8000/api/docs"
	$(MAKE) dev-backend & $(MAKE) dev-frontend & wait

docker-up: ## Start all services with Docker Compose
	docker compose up --build -d
	@echo "🚀 Services starting... Dashboard: http://localhost:5173 | API: http://localhost:8000/api/docs"

docker-down: ## Stop all Docker services
	docker compose down

docker-logs: ## View Docker logs
	docker compose logs -f

test: ## Run backend test suite
	cd backend && venv/bin/pytest tests/ -v --cov=app --cov-report=html --cov-report=term-missing
	@echo "📊 Coverage report: backend/htmlcov/index.html"

test-fast: ## Run tests without coverage
	cd backend && venv/bin/pytest tests/ -v -x

lint: ## Run code quality checks
	cd backend && venv/bin/python -m flake8 app/ --max-line-length=120 --ignore=E203,W503
	cd frontend && npm run lint

migrate: ## Run Alembic database migrations (requires alembic setup)
	@echo "⚠️  No Alembic migrations yet — tables are auto-created on backend startup (SQLite/Postgres)"

install-backend: ## Install backend Python dependencies
	cd backend && venv/bin/pip install -r requirements.txt

install-frontend: ## Install frontend npm dependencies
	cd frontend && npm install

clean: ## Remove build artifacts and caches
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf backend/htmlcov backend/.coverage 2>/dev/null || true
	rm -rf frontend/dist 2>/dev/null || true
