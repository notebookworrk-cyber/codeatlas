# CODEATLAS Backend

FastAPI + SQLAlchemy 2 + SQLite. Python 3.11+ (3.14 supported).

- `app/main.py` — application factory, middleware, routers, static serving.
- `app/config.py` — typed settings (`CODEATLAS_*` environment).
- `app/database/` — engine, session, SQLite pragmas, migration runner.
- `app/api/` — route handlers by feature.
- `app/core/` — error envelope, logging, security.
- `tests/` — pytest.

Install from `requirements.lock.txt`. Migrations are applied on startup; `alembic` is available for inspection.
