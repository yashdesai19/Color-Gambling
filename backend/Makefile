.PHONY: install up infra down logs migrate revision dev test lint

install:      ## local venv deps
	pip install -e ".[dev]"
infra:        ## only postgres + redis (for local dev / tests)
	docker compose up -d postgres redis
up:           ## full stack: api + postgres + redis
	docker compose up -d --build
down:
	docker compose down
logs:
	docker compose logs -f api
migrate:
	alembic upgrade head
revision:     ## make revision m="message"
	alembic revision --autogenerate -m "$(m)"
dev:          ## run api locally with reload
	uvicorn app.main:app --reload --port 8000
test:
	pytest -q
lint:
	ruff check app tests
