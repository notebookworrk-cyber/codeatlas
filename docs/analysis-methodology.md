# Analysis Methodology

## Supported languages in V1

- Python — parsed with the standard library `ast` module.
- JavaScript, JSX, TypeScript, TSX — parsed with Tree-sitter grammars.

Detection of other languages (Java, C, C++, Go, Rust, C#, etc.) does **not** imply parsing support. They are classified as `unsupported` and counted honestly.

## Pipeline

```
scan -> hash -> plan -> parse -> symbols/imports -> resolve -> persist -> graph/cycles
```

`plan.py` selects only files whose content hash, language or parser version changed. Import resolution is always rebuilt for the whole repository because adding, deleting or renaming a file can change another file's outcome.

## Symbols

Extracted where the syntax provides them: module, class, abstract class, function, async function, method, constructor, getter/setter, arrow function, variable, interface, type alias, enum and namespace. Each symbol stores name, file-local qualified name, type, start/end line, parent symbol, export kind, visibility and language-specific metadata (bases, annotations, type parameters, members).

Nested declarations keep their lexical parent; they are never flattened.

## Imports and evidence

Every import is stored in `imports` with the raw specifier, imported names, per-name bindings (including aliases and type-only flags), line, column, the original source line as evidence, adapter, parser version and resolution outcome.

Python dynamic imports are recognised only when the specifier is a statically visible string literal; computed specifiers are recorded as `<dynamic>` and never resolved.

## Resolution

- Python: repository root, `src/` and configured source roots; relative imports with escape detection; package `__init__.py` and submodule imports; standard library names; manifest-declared external packages.
- JS/TS: relative paths with escape detection, extension candidates, directory `index` files, nearest `tsconfig`/`jsconfig` `baseUrl` and `paths`, workspace package entry points with `exports`/`main`/`module`/`types`, Node builtins, manifest-declared packages.

A bare import is external only when a manifest declares it. Otherwise it remains unresolved. Absolute filesystem specifiers (for example `/etc/passwd`) are never resolved.

## Statuses and confidence

| Parse status | Meaning |
|---|---|
| `success` | Fully parsed. |
| `partial` | Tree-sitter found incomplete syntax; evidence may be partial. |
| `failed` | Syntax or parser failure; no relationships are invented. |
| `unsupported` | Recognised source language without a parser. |
| `skipped` | Binary, oversized or unreadable file. |

| Import outcome | Meaning |
|---|---|
| `resolved_local` | Confirmed by syntax and resolved to an indexed file. |
| `external_declared` | Bare import backed by a project manifest. |
| `standard_library` | Python stdlib or Node built-in. |
| `unresolved` | No local target and no manifest evidence; not an edge. |
| `ambiguous` | Multiple candidates; not an edge. |
| `dynamic_unresolved` | Specifier is not statically known. |
| `unsupported` | Resolution not attempted. |

Confidence (`confirmed`, `inferred`, `unresolved`) is independent of outcome. Only `resolved_local` imports create rows in `dependencies`. Edge direction: **A → B means A depends on B**. Impact analysis traverses reverse edges.

Cycles are strongly connected components of the static graph, persisted per run with internal edges. They describe structural loops, not runtime failures.

## Known limitations

- No runtime analysis: reflection, dependency injection, generated modules and computed import strings may be missed.
- `tsconfig` `extends` is bounded, contained to the repository and shallowly merged; package-name `extends` are skipped.
- Python distribution names that differ from import names can produce unresolved imports.
- Tree-sitter `exports` handling covers exact entries and single-`*` patterns, not all conditional shapes.
- Malformed Python files are marked `failed` and yield no imports.
- Binary files are never parsed. Oversized files are skipped, never truncated.
