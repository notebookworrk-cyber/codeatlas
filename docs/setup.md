# CODEATLAS Development Setup

## Prerequisites

- Windows 10/11 (PowerShell), macOS, or Linux.
- Node.js 22+ and npm.
- Python 3.11+ (CPython 3.12–3.14 recommended). On Windows, `py -3.12` or `py -3.14`.
- Git.
- No paid services. No Docker.

## Backend

```powershell
cd D:\CODEATLAS
py -3.14 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install --upgrade pip
backend\.venv\Scripts\pip install -r backend\requirements.lock.txt
```

Run migrations and start the API (loopback `127.0.0.1:8000`):

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

The application also applies pending migrations on startup. Health check: `http://127.0.0.1:8000/api/health`. Interactive API docs: `http://127.0.0.1:8000/docs`.

## Frontend

```powershell
cd frontend
npm ci
npm run dev
```

Vite serves `http://127.0.0.1:5173` and proxies `/api` to `http://127.0.0.1:8000`.

## Scripts

- `scripts\setup.ps1` — create venv, install backend + frontend dependencies, apply migrations.
- `scripts\dev.ps1` — start backend and frontend together.
- `scripts\test.ps1` — run backend tests, frontend tests, typecheck, lint.

## Data location

Indexed metadata is stored outside analyzed repositories. Default: `%LOCALAPPDATA%\CODEATLAS`. Override with `CODEATLAS_DATA_DIR`. The active path is shown in Settings. Source code is never copied into the database; only analysis metadata is stored.
