# Analysis Methodology

## Supported languages in V1

- Python — parsed with the standard library `ast` module (most accurate for Python imports, scopes and complexity).
- JavaScript, JSX, TypeScript, TSX — parsed with Tree-sitter grammars.

Detection of other languages (Java, C, C++, Go, Rust, C#, etc.) does **not** imply parsing support. They are classified as `unsupported`.

## Pipeline

```
scan -> hash -> parse -> symbols/imports -> resolve -> persist -> graph
```

## Symbols

Extracted where the syntax provides them: module, class, function, async function, method, arrow function, interface, type alias, enum. Each symbol stores name, qualified name, type, start/end line, parent and export/visibility information.

V1 does **not** extract a runtime call graph.

## Imports and evidence

Every import is stored in `imports` with the raw specifier, imported names, alias, import kind, source line/column, the original source line as evidence, the adapter name, and the resolution outcome.

## Resolution

- Python: relative imports, package directories and `__init__.py`, module files, top-level and `src/` source roots. Ambiguous matches remain unresolved with candidates listed.
- JS/TS: relative paths, extension candidates (`.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`, `.d.ts`, `.json`), `index` files, `tsconfig`/`jsconfig` `baseUrl` and `paths`, Node builtins, scoped package roots.

## Confidence and labels

| Status | Meaning |
|---|---|
| `resolved_local` | Confirmed by syntax and resolved to a file in the repository. |
| `external` | Bare package specifier not found locally (package root recorded). |
| `builtin` | Python stdlib or Node builtin. |
| `unresolved` | No local target found; not an edge. |
| `ambiguous` | Multiple candidates; not an edge. |
| `dynamic_unresolved` | Dynamic specifier not statically known. |

Confidence: `confirmed`, `inferred`, `unresolved`.

Only `resolved_local` imports create rows in `dependencies`. Unresolved and external imports cannot become graph edges. Edge direction: **A → B means A depends on B**. Impact analysis traverses reverse edges.

## Known limitations

- No runtime analysis: dynamic imports with computed strings, reflection, dependency injection, runtime configuration and generated modules may be missed.
- TS path aliases require a readable `tsconfig.json`/`jsconfig.json` with simple `baseUrl`/`paths`; complex `extends` chains or non-standard aliases may not resolve.
- Python namespace packages and editable-install layouts outside `src/` may remain unresolved.
- `__all__` is honored for Python export marking; re-export semantics beyond syntax are not modeled.
- Tree-sitter files with syntax errors are marked `partial`; extraction is best-effort.
- Malformed Python files are marked `error` and yield no imports (no relationships are invented).
- Binary files are never parsed.
