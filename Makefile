.PHONY: help install setup db-up db-down generate-data run test format lint clean

help:  ## Show this help message
	@echo "Usage: make [target]"
	@echo ""
	@echo "Targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

install:  ## Install dependencies with Poetry
	poetry install

install-pip:  ## Install dependencies with pip
	pip install -r requirements.txt

setup: install db-up generate-data  ## Complete setup (install, start DB, generate data)
	@echo ""
	@echo "Setup complete! Run 'make run' to start the server."

db-up:  ## Start PostgreSQL with Docker Compose
	docker-compose up -d
	@echo "Waiting for PostgreSQL to be ready..."
	@sleep 5

db-down:  ## Stop PostgreSQL
	docker-compose down

generate-data:  ## Generate synthetic transaction data
	python scripts/generate_data.py

run:  ## Run the FastAPI application
	python run.py

test:  ## Run tests
	pytest -v

test-cov:  ## Run tests with coverage
	pytest --cov=app --cov-report=html --cov-report=term

format:  ## Format code with Black
	black app/ tests/ scripts/

lint:  ## Lint code with Ruff
	ruff app/ tests/ scripts/

type-check:  ## Type check with mypy
	mypy app/

clean:  ## Clean up generated files
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
	rm -rf checkpoints/*.db

pre-commit-install:  ## Install pre-commit hooks
	pre-commit install

pre-commit-run:  ## Run pre-commit on all files
	pre-commit run --all-files
