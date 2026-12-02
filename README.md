# CODEATLAS

**Navigate the complexity of code.**

CODEATLAS is a local-first software architecture and codebase analysis platform. It scans a repository with safe static analysis, builds an evidence-backed architecture model, visualises dependencies, and shows what a change might affect. Source code never leaves the machine; analysed repositories are never executed or modified.

> **Status:** active development. Backend 55 tests passing (2 skipped), frontend build and E2E suite present. Static analysis has documented limits — see *Known limitations*.

## Why it exists

Understanding an unfamiliar repository normally means opening file after file. CODEATLAS answers directly: where the main functionality lives, which modules depend on each other, what imports a file, which modules a change affects, where cycles and hotspots are, and how the architecture changed between commits.

## Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite, React Flow (`@xyflow/react`), Zustand, TanStack Query, Tailwind |
| Backend | Python 3.11+ (3.14 supported), FastAPI, Pydantic, SQLAlchemy 2, Alembic, GitPython, Tree-sitter, NetworkX, pathspec |
| Analysis | Python `ast`; Tree-sitter for JS/JSX/TS/TSX |
| Tests | pytest (backend), Vitest + Testing Library + Playwright (frontend) |

## Features

- Safe scanner: `.gitignore` and `.codeatlasignore` support, size caps, binary detection, no symlink following, progress and cancellation.
- Incremental indexing with content hashes, stale-relationship removal and interrupted-run recovery.
- Architecture explorer with four layouts, filters, focus scoping and an inspector showing source evidence.
- Dependency intelligence: incoming/outgoing edges, external packages, unresolved imports and cycle detection.
- Change-impact analysis with direct/indirect/related levels, dependency paths and explicit limitations.
- Git intelligence: read-only status, history, commit comparison and architecture evolution without checkout.
- Code-health metrics: LOC, complexity, nesting, function length, hotspots and findings with source links.
- Deterministic Markdown/HTML/JSON documentation export and SVG/PNG graph export.
- Global file/symbol/import search with keyboard navigation.

## Architecture

```mermaid
flowchart LR
  A[Local repository] --> B[Safe scanner]
  B --> C[Static analysis<br/>ast + Tree-sitter]
  C --> D[Resolver<br/>local / external / unresolved]
  D --> E[(SQLite model)]
  E --> F[FastAPI services]
  F --> G[React architecture explorer]
  F --> H[Impact + health + docs export]
```

## Project structure

```
backend/app/     scanner, parsers, analysis, resolver, graph, git, api, services
frontend/src/    explorer, graph views, panels, state, API client
docs/            setup, architecture, API and usage notes
fixtures/        synthetic repositories used by tests
screenshots/     real captures at 1280x800, 1440x900 and 1920x1080
scripts/         setup and benchmark helpers
```

## Run locally

Requirements: Node 22+, Python 3.11+. No Docker.

```powershell
.\scripts\setup.ps1            # venv, pinned dependencies, migrations, frontend install
.\scripts\dev.ps1              # start backend and frontend
```

Manual setup is documented in [`docs/setup.md`](docs/setup.md).

## Tests

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -q

cd ..\frontend
npm test -- --run
npm run build
```

Measured on this machine: backend **55 passed, 2 skipped**.

## Known limitations

- Static analysis cannot prove runtime behaviour; computed imports, reflection, DI and generated modules may be missed.
- Distribution names that differ from import names (for example `Pillow` / `PIL`) can be reported as unresolved.
- Malformed Python files are marked `error`; Tree-sitter files with syntax errors are marked `partial`.
- Runtime call graphs, AI summaries, Electron, Docker and multi-user support are out of scope.

## Roadmap

1. More language parsers (Go, Rust, C#).
2. Runtime-informed analysis behind explicit user consent.
3. shareable, redacted architecture reports.
4. Comparison between arbitrary branches without checkout.

## Licence

MIT. See `LICENSE`.
