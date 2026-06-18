.PHONY: run test test-backend test-frontend lint format type-check check clean

# Run development server
run:
	uv run uvicorn main:app --reload

# Run all tests
test: test-backend test-frontend

# Run backend tests with coverage
test-backend:
	uv run pytest tests/ -v --cov=main --cov-report=term-missing

# Run frontend tests
test-frontend:
	node --test frontend/js/tests/*.test.js

# Lint
lint:
	uv run ruff check

# Format
format:
	uv run ruff format

# Run type checker
type-check:
	uv run ty check

# Run all pre-commit hooks
check:
	uv run pre-commit run --all-files

# Clean cache files
clean:
	rm -rf .pytest_cache .ruff_cache __pycache__ tests/__pycache__ frontend/js/tests/__pycache__
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	rm -f .coverage
