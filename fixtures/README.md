# CODEATLAS test fixtures

Isolated, minimal repositories with known expected outputs. Tests copy fixtures to a temp directory; real user repositories are never used as test targets.

- `01-python-basic` — small Python project; `main` imports `lib.util.helper`.
- `02-python-relative` — relative imports, packages and a `src/` layout.
- `03-javascript` — JS imports, `require`, dynamic `import()` and external packages.
- `04-typescript` — TypeScript with `tsconfig` `baseUrl` and `paths` alias.
- `05-react-tsx` — React TSX project with JSX.
- `06-mixed` — Python plus JavaScript in one repository.
- `07-circular` — two-file Python import cycle.
- `08-unresolved` — missing relative import, external package and Node builtin.
- `09-aliased` — TypeScript path alias using `@/*`.
- `10-large-simulation` — generated large repository (created by benchmark script).
- `11-excluded` — `.gitignore` and excluded directories (`node_modules`).
- `12-symlinks` — symbolic links (created by test; skipped if privileges unavailable).
- `13-malformed` — Python syntax error plus a valid file.
- `14-unusual-names` — spaces, dots and non-ASCII filenames.
- `15-impact` — direct/indirect dependents, a cycle and an unresolved import for impact tests.

Expected analysis results are asserted in `backend/tests/test_analysis.py`. No fake data is used by the application; fixtures are test-only.
