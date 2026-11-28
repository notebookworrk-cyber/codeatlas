"""Python module resolution: relative imports, packages, __init__.py, src layout, aliases."""

from __future__ import annotations

import sys

from app.resolver.base import (
    AMBIGUOUS,
    BUILTIN,
    CONFIDENCE_CONFIRMED,
    EXTERNAL,
    RESOLVED_LOCAL,
    UNRESOLVED,
    FileInfo,
    Resolution,
    norm_path,
    parent_posix,
)

PYTHON_EXTENSIONS = (".py", ".pyi")
_STDLIB = frozenset(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else frozenset()


def detect_python_source_roots(files: dict[str, FileInfo]) -> list[str]:
    """Candidate source roots. '' = repo root; 'src' if present."""
    roots = [""]
    if any(p.startswith("src/") for p in files):
        roots.append("src")
    # package directories containing __init__.py at top level
    for p in files:
        if p.endswith("/__init__.py") or p == "__init__.py":
            parent = parent_posix(p)
            if parent and parent not in roots and "/" not in parent:
                roots.append(parent)
    return roots


def _strip_suffix(name: str) -> str:
    for suf in PYTHON_EXTENSIONS:
        if name.endswith(suf):
            return name[: -len(suf)]
    return name


def _candidate_paths(base: str, parts: list[str]) -> list[str]:
    """Given base dir + module parts, yield candidate file paths (module + package)."""
    if not parts:
        return _package_init_candidates(base)
    joined = "/".join(parts)
    sub = norm_path(f"{base}/{joined}") if base else joined
    candidates = [
        f"{sub}.py",
        f"{sub}.pyi",
        f"{sub}/__init__.py",
        f"{sub}/__init__.pyi",
    ]
    return [norm_path(c) for c in candidates if norm_path(c)]


def _package_init_candidates(base: str) -> list[str]:
    base = norm_path(base)
    return [norm_path(f"{base}/__init__.py"), norm_path(f"{base}/__init__.pyi")]


def _existing(candidates: list[str], files: dict[str, FileInfo]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for c in candidates:
        if c in files and files[c].language == "python" and c not in seen:
            out.append(c)
            seen.add(c)
    return out


def _try_module(
    parts: list[str],
    source_roots: list[str],
    files: dict[str, FileInfo],
    *,
    bases: list[str] | None = None,
) -> list[str]:
    found: list[str] = []
    search_bases = bases if bases is not None else [norm_path(r) for r in source_roots]
    for base in search_bases:
        for cand in _candidate_paths(base, parts):
            if cand in files and files[cand].language == "python":
                found.append(cand)
    # dedupe
    unique: list[str] = []
    seen: set[str] = set()
    for c in found:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    return unique


def resolve_python(
    *,
    source_path: str,
    module: str | None,
    level: int,
    imported_names: list[str],
    import_kind: str,
    files: dict[str, FileInfo],
    source_roots: list[str],
) -> Resolution:
    src = norm_path(source_path)
    src_dir = parent_posix(src)

    # Dynamic `importlib` not statically resolvable here (handled by caller for literals).
    if module is None and level == 0:
        return Resolution(status=UNRESOLVED, reason="no module specifier")

    # Built-in stdlib
    if level == 0 and module:
        top = module.split(".")[0]
        if top in _STDLIB:
            return Resolution(status=BUILTIN, is_builtin=True, package_name=top, confidence=CONFIDENCE_CONFIRMED)

    parts = [p for p in (module or "").split(".") if p]

    if level > 0:
        # relative import
        package_dir = src_dir
        for _ in range(level - 1):
            package_dir = parent_posix(package_dir)
        base = package_dir
        # module parts appended to package dir
        candidates: list[str] = []
        if parts:
            candidates = _candidate_paths(base, parts)
        # `from . import name` -> submodule `name`
        if not parts and imported_names:
            for name in imported_names:
                if name == "*":
                    candidates.extend(_package_init_candidates(base))
                else:
                    candidates.extend(_candidate_paths(base, [name]))
        if not parts and not imported_names:
            candidates.extend(_package_init_candidates(base))
        existing = _existing(candidates, files)
        if len(existing) == 1:
            return Resolution(status=RESOLVED_LOCAL, target_path=existing[0], confidence=CONFIDENCE_CONFIRMED)
        if len(existing) > 1:
            return Resolution(status=AMBIGUOUS, candidates=existing, reason="multiple candidate modules", confidence="inferred")
        return Resolution(
            status=UNRESOLVED,
            reason=f"relative import '{module or ''}' level={level} not found in indexed files",
            candidates=candidates,
        )

    # absolute import
    existing = _try_module(parts, source_roots, files)
    if len(existing) == 1:
        return Resolution(status=RESOLVED_LOCAL, target_path=existing[0], confidence=CONFIDENCE_CONFIRMED)
    if len(existing) > 1:
        return Resolution(status=AMBIGUOUS, candidates=existing, reason="multiple source roots match", confidence="inferred")

    # external package
    package = parts[0] if parts else (module or "")
    return Resolution(
        status=EXTERNAL,
        package_name=package,
        confidence=CONFIDENCE_CONFIRMED,
        reason="not found in repository; treated as external package",
    )
