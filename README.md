# CODEATLAS

**Navigate the complexity of code.**

CODEATLAS is a local-first software architecture and codebase analysis platform. It scans a local repository with safe static analysis, builds an evidence-backed architecture model, visualizes dependencies, and shows what might be affected by a change. Source code never leaves your machine; nothing in an analyzed repository is executed or modified.

> Status: **M0 foundation in progress.** See [docs/architecture.md](docs/architecture.md) for the design and [docs/setup.md](docs/setup.md) for local development. No analytical features are claimed as working yet.

## Stack

- Frontend: React 19, TypeScript, Vite, Tailwind CSS, React Flow, Zustand, TanStack Query, Lucide.
- Backend: Python 3.11+ (3.14 supported), FastAPI, Pydantic, SQLAlchemy, SQLite, GitPython, Tree-sitter, NetworkX.
- Testing: pytest + HTTPX, Vitest + React Testing Library, Playwright.

## Principles

1. **Understandability** — complex repositories become easier to understand.
2. **Accuracy** — every dependency has traceable source evidence.
3. **Interactivity** — explore relationships rather than read static reports.
4. **Transparency** — uncertainty and analysis limitations are communicated.
5. **Privacy** — source code remains on the user's machine.

## Non-negotiables

- Repository code is never executed during analysis.
- Dependencies come from actual source evidence; unresolved imports are never treated as resolved.
- No package installation, no build commands, no repository modification, no Git checkout/reset/commit/push.
- Source code remains local; no mandatory cloud, accounts, or telemetry.
