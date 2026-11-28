# Milestone 02 report — Core intelligence engine (accuracy pass)

This report records what was actually implemented and verified. It covers the
Prompt 02 acceptance criteria that were not already satisfied by the earlier
analysis milestone; it does not rebuild scanning, onboarding or the UI shell.

## Implementation

### Created

- `backend/app/analysis/manifests.py` — dependency declarations read as data.
- `backend/app/analysis/plan.py` — incremental file selection.
- `backend/app/analysis/analysis_job_service.py` — analysis-only jobs.
- `backend/app/models/analysis_error.py`, `backend/app/models/dependency_cycle.py`.
- `backend/alembic/versions/0005_analysis_evidence.py`, `0006_analysis_reports.py`.
- `frontend/src/components/AnalysisPanel.tsx`, `frontend/src/components/FileInspector.tsx`.
- Fixtures `20-python-intelligence`, `21-js-intelligence`, `22-cycles-advanced`.
- Tests `tests/test_analysis_accuracy.py`, `tests/test_analysis_lifecycle.py`.

### Modified

- Parsers: typed `ParseIssue`/`ImportBinding`/symbol metadata; canonical statuses.
- Python adapter: scope stack, nested symbols, variables, annotations, dynamic imports.
- Tree-sitter adapter: symbol hierarchy, export kinds, visibility, bindings, type-only imports, error locations.
- Resolvers: manifest-backed external classification, Python submodule/multi-target resolution, workspace packages, `exports`, path containment.
- `analysis_service.py`: incremental planning, full re-resolution, atomic single-transaction replacement, real report counts, structured errors, persisted cycles.
- `scan_service.py`: analysis stages, cancellation propagation, file analysis state.
- APIs: analysis job endpoints, per-file endpoints, symbol search, pagination, extended schemas.
- Frontend: analysis overview panel, explorer file inspector, dependency evidence/cycle details.
- Documentation and README.

### Reused without rebuilding

Scanner, file index, exclusions, Git services, architecture graph, impact analyzer, health, docs and search.

## Language support

- Python (`python-ast-2`): modules, classes, functions, async functions, methods, nested functions/classes, variables, decorators, bases, annotations, `__all__`, `if TYPE_CHECKING`, literal dynamic imports. Malformed source returns `failed` with a positioned issue.
- JS/JSX/TS/TSX (`tree-sitter-js-2`): classes, abstract classes, functions, generators, methods, constructors, getters/setters, fields, variables, arrow functions, interfaces, type aliases, enums, namespaces, export kinds, visibility, per-name bindings, type-only imports, re-exports, `require`, dynamic imports. Syntax errors yield `partial` with located issues.
- Not supported: runtime call graphs, computed import strings, full TypeScript `exports` condition matrices, package-name `extends`.

## Analysis results (ground truth)

- `20-python-intelligence`: 5 local edges including `from pkg import sub` submodule resolution and literal `importlib.import_module`; `numpy` → `external_declared` with `requirements.txt` evidence; `os` → `standard_library`; nested hierarchy `Service.run.inner` and `outer.Nested`; annotation and bases metadata.
- `21-js-intelligence`: workspace package `@acme/ui` resolves to `packages/ui/index.js`; `react` → `external_declared` from `package.json`; `not-declared` → `unresolved`; type-only and mixed bindings distinguished; `tsconfig` path alias resolves with method `tsconfig_paths`; class method/field metadata verified.
- `22-cycles-advanced`: one 3-file SCC, one 2-file SCC and one self-loop, each with internal edge counts and `structural` status.
- `13-malformed`: malformed Python is `failed` with no invented imports; valid file remains `success`.
- `08-unresolved`: undeclared bare package stays `unresolved`; Node builtin recorded as standard library; no edges for unresolved/external imports.

## Persistence and lifecycle

- Migration `0005` preserves seeded 0004 rows, maps legacy statuses, backfills repository/language, deduplicates symbols and relaxes dependency uniqueness to `(import_id, target_file_id)`.
- Migration `0006` adds reports, structured errors and persisted cycle groups.
- Incremental tests: a no-change analysis parses zero files; a newly indexed module turns an unresolved import into a local edge; deleting the module removes the edge; unchanged symbol IDs are preserved.
- Cancellation and duplicate-job tests pass; a simulated engine failure leaves the previous dependency edges intact.

## Verification

- `scripts/test.ps1`: **55 passed, 2 skipped** backend tests; ruff clean; mypy strict clean (84 files).
- Frontend typecheck, ESLint, Vitest (**2 passed**) and production build pass.
- Benchmark on the development machine: 15.5 s / 55.7 s / 208.7 s for 1k / 5k / 20k files (see `docs/performance.md`).
- No Playwright run was performed in this pass; prior E2E coverage remains unchanged.

## Remaining limitations

- Incremental analysis only sees files that are present in the repository index; a new or deleted file requires a scan refresh before analysis.
- Python distribution names differing from import names (Pillow → PIL) remain unresolved unless declared under the import name.
- Tree-sitter `exports` support covers exact keys and single-`*` patterns; complex conditional matrices may stay unresolved.
- `tsconfig.extends` is bounded, repository-contained and shallow.
- Parsing is sequential (bounded concurrency = 1) to keep SQLite writes consistent; full 20k analysis takes about 3.5 minutes on this 2-core test machine.
- The Architecture Explorer and Impact Analyzer were not expanded in this milestone.
