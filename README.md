# CODEATLAS

**Navigate the complexity of code.**

CODEATLAS is a local-first software architecture and codebase analysis platform. It scans a local repository using safe static analysis, builds an evidence-backed architecture model, visualizes dependencies, and shows what might be affected by a change. Source code never leaves your machine; nothing in an analyzed repository is executed or modified.

![CODEATLAS architecture explorer](screenshots/architecture-1440x900.png)

## Problem

Understanding an unfamiliar repository normally means manually opening file after file. CODEATLAS answers questions directly:

- What is this project made of, and where does the main functionality live?
- Which modules depend on each other, and what imports this file?
- Which modules might be affected if I modify something?
- Where are the circular dependencies and architectural hotspots?
- What changed between two Git commits, and how did the architecture evolve?
- Where should I start exploring?

## Principles

1. **Understandability** — complex repositories become easier to understand.
2. **Accuracy** — every dependency has traceable source evidence.
3. **Interactivity** — explore relationships rather than read static reports.
4. **Transparency** — uncertainty and analysis limitations are communicated.
5. **Privacy** — source code remains on the user's machine.

## Screenshots

| View | Screenshot |
|---|---|
| First launch | ![Onboarding](screenshots/01-onboarding-1440x900.png) |
| Overview | ![Overview](screenshots/overview-1440x900.png) |
| Repository explorer | ![Explorer](screenshots/explorer-1440x900.png) |
| Architecture graph | ![Architecture](screenshots/architecture-1440x900.png) |
| Dependencies | ![Dependencies](screenshots/dependencies-1440x900.png) |
| Impact analysis | ![Impact](screenshots/impact-1440x900.png) |
| Git intelligence | ![Git](screenshots/git-1440x900.png) |
| Code health | ![Health](screenshots/health-1440x900.png) |
| Documentation | ![Docs](screenshots/documentation-1440x900.png) |
| Search | ![Search](screenshots/search-1440x900.png) |
| Light theme | ![Light](screenshots/light-theme-overview-1440x900.png) |

Screenshots were captured from a real repository created during automated tests, at 1280×800, 1440×900 and 1920×1080.

## Features

- **Repository onboarding** — native folder picker or path input, review detected languages, estimated file count and exclusions before indexing.
- **Safe scanner** — default exclusions, `.gitignore`, `.codeatlasignore`, user patterns, symlinks not followed, size caps, binary detection, permissions tolerated, progress and cancellation.
- **Incremental indexing** — content hashes, parse status, stale-relationship removal, interrupted-run recovery, full and incremental modes.
- **Static analysis** — Python (stdlib `ast`), JavaScript, JSX, TypeScript, TSX (Tree-sitter); symbols, imports, evidence, local resolution and external/unresolved separation.
- **Architecture explorer** — interactive React Flow graph, file/directory granularity, four layouts, focus-based scoping, filters, inspector with source evidence.
- **Dependency intelligence** — incoming/outgoing edges, external packages, unresolved imports, cycle detection.
- **Change impact analyzer** — reverse dependency traversal, direct/indirect/related levels, dependency paths, cycle groups, explicit limitations, graph highlighting.
- **Git intelligence** — read-only status, commit history, commit details, file comparison, architecture evolution across revisions with no checkout.
- **Code health** — LOC, language distribution, complexity, nesting, function length, hotspots, cycles, unresolved imports, findings with source links.
- **Documentation** — deterministic Markdown/HTML/JSON and SVG/PNG graph export.
- **Global search** — files, symbols and imports; keyboard navigation and Ctrl/Cmd+K.
- **Local-first** — no accounts, cloud, telemetry or source uploads.

## Supported languages

| Language | Parsing | Notes |
|---|---|---|
| Python | Yes (`ast`) | Nested symbols, annotations, relative imports, packages, `src/` layouts, stdlib and manifest-backed external classification, literal dynamic imports. |
| JavaScript | Yes (Tree-sitter) | Classes, methods, variables, `require`, dynamic `import()`, re-exports, per-name bindings, manifest-backed packages. |
| JSX | Yes (Tree-sitter) | JS import syntax plus JSX nodes. |
| TypeScript | Yes (Tree-sitter) | Interfaces, type aliases, enums, generics, type-only imports, `tsconfig` `baseUrl`/`paths`, workspace packages. |
| TSX | Yes (Tree-sitter) | TS + JSX. |

External dependencies are confirmed only when a declaration exists in `requirements*.txt`, `pyproject.toml`, `package.json` or another supported manifest. Undeclared bare imports remain `unresolved` and never become graph edges.

Java, C, C++, Go, Rust, C#, JSON, Markdown and other files are classified but not parsed in V1. Detection never claims parsing support.

## Analysis methodology

```
Repository Scanner
  -> File Index (hashes, metadata, parse status)
  -> Language Detector
  -> Language Adapter
  -> Syntax Parser
  -> Symbol Extractor
  -> Import Extractor
  -> Dependency Resolver
  -> Relationship Graph
  -> Analysis Store (SQLite)
```

- `imports` records every extracted import with raw specifier, line, column, evidence and resolution outcome.
- `dependencies` records **only resolved local edges**. Unresolved and external imports cannot become graph edges.
- Edge convention: **A → B means A depends on B**. Impact analysis traverses reverse edges.
- Import outcomes: `resolved_local`, `external_declared`, `standard_library`, `unresolved`, `ambiguous`, `dynamic_unresolved`, `unsupported`.
- Parse outcomes: `success`, `partial`, `failed`, `unsupported`, `skipped`; a separate `analysis_state` marks files as current or stale.
- Confidence labels: `confirmed`, `inferred`, `unresolved`. Confidence and outcome are stored separately.
- Incremental analysis reuses symbols and imports for unchanged files, but always re-resolves imports against the current file index and manifests.
- Cyclomatic complexity = 1 + decision points; nesting and function length are measured, not graded. See [docs/analysis-methodology.md](docs/analysis-methodology.md).

## Architecture

```mermaid
flowchart LR
  UI[React + Vite SPA] -->|local /api| API[FastAPI]
  API --> SVC[Services]
  SVC --> SCAN[Scanner]
  SVC --> PARSE[Parsers / Adapters]
  SVC --> RESOLVE[Dependency resolver]
  SVC --> GRAPH[Graph + impact algorithms]
  SVC --> GIT[Read-only Git]
  SVC --> DOCS[Documentation renderers]
  SVC --> DB[(SQLite WAL + FTS-ready schema)]
```

Frontend: React 19, TypeScript 5.9, Vite 7, Tailwind 4, React Flow, Zustand, TanStack Query, Radix-free custom UI primitives, Lucide, Dagre, d3-force, Inter/JetBrains Mono (self-hosted).

Backend: Python 3.11+ (3.14 supported), FastAPI, Pydantic, SQLAlchemy 2, Alembic, GitPython, Tree-sitter, NetworkX, pathspec.

## Security and privacy

- Repository code is never executed; no setup scripts, builds or installs.
- Repository files and Git state are never modified: no checkout, reset, clean, commit or push.
- Backend binds to `127.0.0.1`; CORS and origin/host checks are enforced.
- Every file read goes through a canonical, repository-relative path check; traversal and symlink escapes are rejected.
- Metadata is stored outside analyzed repositories. Path is shown in Settings and `/api/system/info`.
- No accounts, telemetry, source uploads or external AI.

## Installation

```powershell
git clone <repository-url>
cd CODEATLAS
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\dev.ps1
```

Open `http://127.0.0.1:5173`. API docs: `http://127.0.0.1:8000/docs`.

Manual setup details: [docs/setup.md](docs/setup.md). Node 22+ and Python 3.11+ are required; no Docker.

## Development

- `scripts\setup.ps1` — venv, pinned dependencies, migrations, frontend install.
- `scripts\dev.ps1` — backend and frontend together.
- `scripts\test.ps1` — backend pytest/ruff/mypy and frontend typecheck/lint/Vitest/build.
- `npx playwright test` — end-to-end and screenshot tests (system Chrome channel).
- `python backend/scripts/benchmark.py --sizes 1000 5000 20000` — synthetic performance benchmark with backend running.

Project layout: `backend/app`, `frontend/src`, `fixtures`, `docs`, `screenshots`, `scripts`. Fixtures are test-only; the application never ships or uses fake data.

## Testing

- Backend: pytest with HTTPX, fixture repositories with asserted ground truth for resolution, cycles, impact, Git, health and docs.
- Frontend: Vitest + React Testing Library; Playwright covers onboarding, scanning, graph, impact, Git read-only behavior, documentation export and screenshots.
- Visual checks at 1280×800, 1440×900 and 1920×1080.
- Performance observations: [docs/performance.md](docs/performance.md).

## Known limitations

- Static analysis cannot guarantee runtime behavior. Dynamic imports with computed strings, reflection, dependency injection, runtime configuration and generated modules may be missed.
- TS path aliases require a readable `tsconfig.json`/`jsconfig.json`; `extends` chains are bounded and shallowly merged, and package-name `extends` are skipped.
- Python distribution names that differ from import names (for example `Pillow` → `PIL`) are reported as unresolved unless the import name itself is declared.
- Workspace package `exports` resolution supports exact paths and single-`*` patterns, but not every conditional or nested pattern.
- Malformed Python files are marked `error` and yield no relationships; Tree-sitter files with syntax errors are marked `partial`.
- Git architecture comparison uses Git objects, not a checkout, and does not re-read a revision's `tsconfig` path aliases.
- Code health thresholds are descriptive; there is no overall score.
- V1 targets desktop screens and has no file watcher — use incremental refresh.
- Runtime call graphs, AI summaries, Electron, Docker and multi-user support are out of scope.

## Roadmap

- Additional language adapters (Java, Go, Rust, C/C++, C#).
- Semantic symbol resolution and safer re-export modeling.
- File watching with automatic incremental refresh.
- Optional runtime-informed analysis with explicit user consent.
- Collaborative workspaces (only with explicit local/private design).

## License

MIT — see [LICENSE](LICENSE).
