"""Path safety: canonicalization, traversal prevention, symlink escape prevention."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

from app.core.errors import AppError

REPOSITORY_NOT_FOUND = "repository_not_found"
PATH_TRAVERSAL = "path_traversal"
INVALID_REPOSITORY = "invalid_repository"


def canonical_repo_root(path: str) -> Path:
    """Canonicalize a user-provided repository root. Raises AppError."""
    if not path or not path.strip():
        raise AppError(INVALID_REPOSITORY, "Repository path is empty.", status_code=400)
    expanded = Path(os.path.expanduser(path.strip()))
    try:
        resolved = expanded.resolve(strict=False)
    except OSError as exc:
        raise AppError(INVALID_REPOSITORY, f"Cannot resolve path: {exc}", status_code=400) from exc
    if not resolved.exists():
        raise AppError(REPOSITORY_NOT_FOUND, f"Path does not exist: {path}", status_code=404)
    if not resolved.is_dir():
        raise AppError(INVALID_REPOSITORY, "Path is not a directory.", status_code=400)
    return resolved


def safe_resolve(root: Path, relative: str) -> Path:
    """Resolve `relative` inside `root`, preventing traversal and symlink escapes."""
    root = root.resolve()
    raw = (relative or "").replace("\\", "/").strip()
    if not raw or raw in {".", "./"}:
        return root

    # Reject absolute paths and drive-letter / UNC forms.
    pure = PurePosixPath(raw)
    if pure.is_absolute() or raw.startswith("//") or raw.startswith("\\\\"):
        raise AppError(PATH_TRAVERSAL, "Absolute paths are not allowed.", status_code=400)
    if len(raw) >= 2 and raw[1] == ":":
        raise AppError(PATH_TRAVERSAL, "Drive-letter paths are not allowed.", status_code=400)

    parts = [p for p in pure.parts if p not in {"", "."}]
    if any(p == ".." for p in parts):
        raise AppError(PATH_TRAVERSAL, "Path traversal ('..') is not allowed.", status_code=400)
    if any(p == "~" for p in parts):
        raise AppError(PATH_TRAVERSAL, "Home expansion is not allowed.", status_code=400)

    candidate = (root / Path(*parts)).resolve(strict=False)
    # Containment check on the resolved (symlink-resolved) path.
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise AppError(
            PATH_TRAVERSAL, "Path escapes repository root.", status_code=400
        ) from exc

    # If a symlink exists, ensure its real target stays inside root.
    if candidate.is_symlink():
        target = candidate.resolve(strict=False)
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise AppError(
                PATH_TRAVERSAL, "Symlink target escapes repository root.", status_code=400
            ) from exc

    return candidate


def is_within(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve(strict=False).relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False
