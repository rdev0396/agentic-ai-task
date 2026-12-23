.PHONY: install dev run up down logs test proofs critic demo reset clean

install:
	@if [ ! -f .env ] && [ -f .env.example ]; then cp .env.example .env; fi
	uv sync --extra dev

dev: install
	uv run uvicorn app.main:app --host $${HOST:-127.0.0.1} --port $${PORT:-8000} --reload

run: install
	uv run uvicorn app.main:app --host $${HOST:-127.0.0.1} --port $${PORT:-8000}

up:
	docker compose up --build -d
	@echo "Running at http://127.0.0.1:8000"

down:
	docker compose down

logs:
	docker compose logs -f

test:
	uv run pytest -v --tb=short

proofs:
	uv run python scripts/run_proofs.py

critic:
	uv run python scripts/prove_critic.py

demo:
	uv run python scripts/generate_demo.py

reset:
	rm -rf data/
	@echo "Cleared data/. Run 'make dev' or 'make up' for a blank slate."

clean:
	rm -rf .pytest_cache **/__pycache__ outputs/style_preview
