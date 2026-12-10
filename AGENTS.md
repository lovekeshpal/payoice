# Payoice: rules for coding agents

## Product
Payoice: receipts, invoices and a client ledger for small service
businesses (first user: an architect). Money must always be correct.

## Stack (do not change without asking)
- Backend: Python 3.14, FastAPI (async), Pydantic v2, pydantic-settings
- DB: PostgreSQL 17, SQLAlchemy 2.0 async + asyncpg, Alembic
- Tooling: uv (never pip), ruff, pytest + pytest-asyncio + httpx
- Frontend (later): Angular latest, standalone components, Signals
- Infra: Docker Compose locally; Cloud Run + Neon in production

## Backend layout
- backend/app/main.py: app creation, router registration only
- backend/app/core/: config.py, db.py and other shared code
- backend/app/modules/<feature>/: models.py, schemas.py,
  service.py (business logic, DB queries), router.py (HTTP only)
- backend/tests/: mirrors app/ structure
- backend/migrations/: Alembic

## Rules
- Money is stored as integer paise (BIGINT). Never floats.
- All timestamps are timezone-aware UTC.
- Every endpoint has Pydantic request and response models.
- Routers stay thin; logic lives in service.py.
- Every feature ships with pytest tests; all tests must pass.
- Schema changes only through Alembic migrations.
- Config only through app.core.config.get_settings().
- Never read, print or modify .env. Add new variables to
  .env.example with a safe placeholder and tell me.
- Do not commit or push. Stop and summarise; I review and commit.

## Angular rules (for later)
Each component in its own folder with exactly four files:
name.component.ts, .html, .css, .spec.ts. No inline templates/styles.

## Definition of done
- `uv run ruff check .` passes in backend/
- `uv run pytest` passes in backend/
- `docker compose up --build` starts cleanly
- Summary lists files changed, commands run, test results, and a
  suggested Conventional Commit message