# CODEATLAS Architecture

## Pipeline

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

## Runtime

- `frontend/` — React + TypeScript single-page app served by Vite in development; built output served by FastAPI in production.
- `backend/` — FastAPI application, synchronous SQLAlchemy 2 against SQLite, in-process background analysis worker, SSE progress.
- Single process, no microservices, no Docker requirement, loopback only.

## Accuracy model

- `imports` table records every extracted import with evidence and resolution outcome.
- `dependencies` table records only **resolved local edges** (source file depends on target file). Unresolved and external imports are never rendered as edges.
- Confidence labels: `confirmed`, `inferred`, `unresolved`, `ambiguous`, `external`.
- Edge direction: an edge from A to B means A depends on or imports B. Impact analysis traverses reverse edges.

## Data

- SQLite (WAL, foreign keys, FTS5 trigram search).
- Metadata stored outside analyzed repositories.
- Migrations applied in order; interrupted runs are recovered on startup.

See milestone progress in `README.md`. Detailed decisions are recorded as milestones land.
