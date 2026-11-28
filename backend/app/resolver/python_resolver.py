"""Python module resolution: relative imports, packages, src layouts, manifests.

Resolution is deterministic and conservative. A module is local only when the
candidate file is present in the repository index. A bare import is external
only when a manifest declares it.
"""

from __future__ import annotations

import sys

from app.analysis.manifests import ManifestIndex
from app.resolver.base import (
    AMBIGUOUS,
    CONFIDENCE_CONFIRMED,
    CONFIDENCE_INFERRED,
    CONFIDENCE_UNRESOLVED,
    EXTERNAL_DECLARED,
    METHOD_MANIFEST,
    METHOD_PACKAGE_INIT,
    METHOD_RELATIVE,
    METHOD_SOURCE_ROOT,
    METHOD_STDLIB,
    RESOLVED_LOCAL,
    STANDARD_LIBRARY,
    UNRESOLVED,
    FileInfo,
    Resolution,
    escapes_root,
    norm_path,
    parent_posix,
)

PYTHON_EXTENSIONS = (".py", ".pyi")
_STDLIB = frozenset(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else frozenset()


def detect_python_source_roots(
    files: dict[str, FileInfo],
    *,
    configured: list[str] | None = None,
) -> list[str]:
    """Candidate import roots: repository root, src/, and configured roots.

    Top-level package directories are *not* roots. Treating them as roots makes
    ``import a`` resolve to ``pkg/a.py`` when the real target is a root-level
    ``a.py``, which is a false edge.
    """
    roots: list[str] = [""]
    paths = set(files)
    if any(p.startswith("src/") for p in paths):
        roots.append("src")
    for root in configured or []:
        clean = norm_path(root)
        if clean and clean not in roots:
            roots.append(clean)
    return roots


def _candidate_paths(base: str, parts: list[str]) -> list[str]:
    if not parts:
        return _package_init_candidates(base)
    joined = "/".join(parts)
    sub = norm_path(f"{base}/{joined}") if base else joined
    candidates = [f"{sub}.py", f"{sub}.pyi", f"{sub}/__init__.py", f"{sub}/__init__.pyi"]
    return [norm_path(c) for c in candidates if norm_path(c)]


def _package_init_candidates(base: str) -> list[str]:
    base = norm_path(base)
    return [norm_path(f"{base}/__init__.py"), norm_path(f"{base}/__init__.pyi")]


def _existing(candidates: list[str], files: dict[str, FileInfo]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        info = files.get(candidate)
        if info is not None and info.language == "python" and candidate not in seen:
            out.append(candidate)
            seen.add(candidate)
    return out


def _package_dir_of(path: str) -> str:
    """Return the directory of a package __init__ module."""
    for suffix in ("/__init__.py", "/__init__.pyi"):
        if path.endswith(suffix):
            return norm_path(path[: -len(suffix)])
    if path == "__init__.py" or path == "__init__.pyi":
        return ""
    return parent_posix(path)


def _is_package_init(path: str) -> bool:
    return path.endswith("__init__.py") or path.endswith("__init__.pyi")


def _submodule_targets(
    base_path: str,
    imported_names: list[str],
    files: dict[str, FileInfo],
) -> tuple[list[str], list[str], str | None]:
    """For ``from pkg import name``, prefer submodules over package attributes."""
    if not _is_package_init(base_path):
        return [base_path], [], None
    package_dir = _package_dir_of(base_path)
    targets: list[str] = []
    candidates_seen: list[str] = []
    reason: str | None = None
    for name in imported_names:
        if name == "*":
            continue
        if escapes_root(name):
            continue
        candidates = _candidate_paths(package_dir, [name])
        candidates_seen.extend(candidates)
        found = _existing(candidates, files)
        if len(found) == 1:
            if found[0] not in targets:
                targets.append(found[0])
        elif len(found) > 1:
            reason = f"multiple candidates for imported name '{name}'"
    if not targets:
        targets = [base_path]
    return targets, candidates_seen, reason


def resolve_python(
    *,
    source_path: str,
    module: str | None,
    level: int,
    imported_names: list[str],
    import_kind: str,
    files: dict[str, FileInfo],
    source_roots: list[str],
    manifest_index: ManifestIndex | None = None,
) -> Resolution:
    src = norm_path(source_path)
    src_dir = parent_posix(src)

    if module is None and level == 0:
        return Resolution(status=UNRESOLVED, reason="no module specifier", resolution_method="none")

    # Standard library takes precedence: a matching directory in a repository
    # is not sufficient evidence that an import refers to a local module.
    if level == 0 and module and module.split(".")[0] in _STDLIB:
        return Resolution(
            status=STANDARD_LIBRARY,
            package_name=module.split(".")[0],
            confidence=CONFIDENCE_CONFIRMED,
            reason="matches Python standard library module names",
            resolution_method=METHOD_STDLIB,
        )

    parts = [p for p in (module or "").split(".") if p]
    if any(escapes_root(p) for p in parts):
        return Resolution(status=UNRESOLVED, reason="module specifier escapes repository", resolution_method="none")

    if level > 0:
        if src_dir == "":
            return Resolution(
                status=UNRESOLVED,
                reason="relative import has no package context (source file is at the repository root)",
                resolution_method="none",
            )
        package_dir = src_dir
        for _ in range(level - 1):
            if package_dir == "":
                return Resolution(
                    status=UNRESOLVED,
                    reason="relative import level exceeds package depth",
                    resolution_method="none",
                )
            package_dir = parent_posix(package_dir)

        candidates: list[str] = []
        if parts:
            candidates = _candidate_paths(package_dir, parts)
        elif imported_names:
            for name in imported_names:
                if name == "*":
                    candidates.extend(_package_init_candidates(package_dir))
                elif not escapes_root(name):
                    candidates.extend(_candidate_paths(package_dir, [name]))
        else:
            candidates = _package_init_candidates(package_dir)

        existing = _existing(candidates, files)
        if len(existing) > 1 and not imported_names:
            return Resolution(
                status=AMBIGUOUS,
                candidates=existing,
                confidence=CONFIDENCE_INFERRED,
                reason="multiple relative module candidates",
                resolution_method=METHOD_RELATIVE,
            )
        if not existing:
            return Resolution(
                status=UNRESOLVED,
                reason=f"relative import '{module or ''}' level={level} not found in indexed files",
                candidates=candidates,
                resolution_method=METHOD_RELATIVE,
            )
        base = existing[0]
        targets, sub_candidates, sub_reason = _submodule_targets(base, imported_names, files)
        method = METHOD_PACKAGE_INIT if _is_package_init(base) else METHOD_RELATIVE
        return Resolution(
            status=RESOLVED_LOCAL,
            target_path=targets[0],
            target_paths=targets,
            candidates=candidates + sub_candidates,
            confidence=CONFIDENCE_CONFIRMED,
            reason=sub_reason,
            resolution_method=method,
        )

    # Absolute import: search configured roots in order.
    found: list[str] = []
    seen: set[str] = set()
    for root in source_roots:
        base = norm_path(root)
        for candidate in _candidate_paths(base, parts):
            if candidate in seen:
                continue
            seen.add(candidate)
            info = files.get(candidate)
            if info is not None and info.language == "python":
                found.append(candidate)
    if len(found) > 1:
        return Resolution(
            status=AMBIGUOUS,
            candidates=found,
            confidence=CONFIDENCE_INFERRED,
            reason="multiple source roots match this module",
            resolution_method=METHOD_SOURCE_ROOT,
        )
    if found:
        base = found[0]
        targets, sub_candidates, sub_reason = _submodule_targets(base, imported_names, files)
        return Resolution(
            status=RESOLVED_LOCAL,
            target_path=targets[0],
            target_paths=targets,
            candidates=[base, *sub_candidates],
            confidence=CONFIDENCE_CONFIRMED,
            reason=sub_reason,
            resolution_method=METHOD_PACKAGE_INIT if _is_package_init(base) else METHOD_SOURCE_ROOT,
        )

    top = parts[0] if parts else (module or "")
    evidence = manifest_index.python_evidence(top) if manifest_index is not None else None
    if evidence is not None:
        return Resolution(
            status=EXTERNAL_DECLARED,
            package_name=evidence.package,
            declared_in=evidence.source_path,
            confidence=CONFIDENCE_CONFIRMED,
            reason=f"declared in {evidence.source_path}",
            resolution_method=METHOD_MANIFEST,
        )
    return Resolution(
        status=UNRESOLVED,
        package_name=top or None,
        confidence=CONFIDENCE_UNRESOLVED,
        reason="not found in repository and not declared in requirements/pyproject",
        resolution_method="none",
    )
