# ColorRush backend

FastAPI + PostgreSQL + Redis backend for ColorRush, a colour prediction game played with **free virtual coins only**.
There is no deposit, no withdrawal and no payments.

Two chats build this in parallel: see [../WORKSPLIT.md](../WORKSPLIT.md) for who owns which files and the API conventions.

## Ports (host)

| Service  | Host port | Notes |
|----------|-----------|-------|
| API      | 8010      | docs at http://localhost:8010/api/docs (not served when ENV=prod) |
| Postgres | 5442      | `colorrush` (dev), `colorrush_test` and `colorrush_test_player` (tests) |
| Redis    | 6390      | db 0 = app, db 1 and 2 = tests |

These ports avoid clashes with another project already running on this machine.

## Run the dev stack (Docker)

```bash
cp .env.example .env
docker compose up -d          # api + postgres + redis; the api runs migrations on start
curl http://localhost:8010/api/health
```

In dev, `docker-compose.override.yml` mounts `app/` and `alembic/` into the api container and reloads on save,
so code changes need no rebuild. Rebuild only after changing `pyproject.toml`: `docker compose up -d --build`.

Production (no code mount, no reload): `docker compose -f docker-compose.yml up -d --build`.

## Local Python environment (tests, migrations, lint)

```bash
python -m venv .venv
.venv\Scripts\activate              # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -e ".[dev]"
```

## Tests

Postgres and Redis must be running (`docker compose up -d postgres redis`). Each chat uses its own test slot,
so two test runs at the same time never wipe each other:

```bash
pytest -q                       # slot "admin" (default): colorrush_test + redis db 1
TEST_SLOT=player pytest -q      # slot "player": colorrush_test_player + redis db 2   (PowerShell: $env:TEST_SLOT='player'; pytest -q)
ruff check app tests
```

A run creates its slot database if needed and resets it with Alembic, so tests never touch the dev data.

## Migrations

```bash
alembic revision --autogenerate -m "message"
alembic upgrade head                          # local database
docker compose exec api alembic upgrade head  # dev stack
alembic downgrade -1
```

The Makefile has shortcuts for the same commands (`make up`, `make test`, …) if you have `make` installed.

## Environment

`ENV` is `dev`, `test` or `prod`. The force-result override and the dev tools only exist when `ENV=dev`.
With `ENV=prod` the app refuses to start if `JWT_SECRET` or `ADMIN_SEED_PASSWORD` are left at their defaults.
