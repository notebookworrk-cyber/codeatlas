"""Architecture comparison across Git revisions without touching the working tree."""

from __future__ import annotations

from app.core.errors import AppError
from app.graph.cycles import find_cycles
from app.parsers.registry import parse_source
from app.resolver.base import RESOLVED_LOCAL, FileInfo
from app.resolver.js_ts_resolver import resolve_js_ts
from app.resolver.python_resolver import detect_python_source_roots, resolve_python
from app.resolver.tsconfig import TsConfig
from app.scanner.classifier import SOURCE_EXTENSIONS
from app.schemas.git import ArchitectureDelta
from git import GitCommandError, Repo

MAX_REVISION_FILES = 3000

LIMITATIONS = [
    "Comparison parses blobs from Git objects; no checkout or working-tree modification occurs.",
    "TypeScript path aliases are not derived from the revision's tsconfig in this version.",
    "File sets are capped; very large revisions may be truncated.",
]


def _source_files_at(repo: Repo, rev: str, max_files: int) -> tuple[list[str], bool]:
    try:
        raw = repo.git.ls_tree("-r", "--name-only", rev)
    except GitCommandError as exc:
        raise AppError("git_revision_error", f"Cannot list files at {rev}: {exc}", status_code=400) from exc
    files = [p for p in raw.splitlines() if p.endswith(tuple(SOURCE_EXTENSIONS))]
    truncated = len(files) > max_files
    return files[:max_files], truncated


def _blob_text(repo: Repo, rev: str, path: str) -> str | None:
    try:
        raw = repo.git.cat_file("-p", f"{rev}:{path}")
    except GitCommandError:
        return None
    if isinstance(raw, bytes):
        return raw[:2 * 1024 * 1024].decode("utf-8", errors="replace")
    return (raw or "")[:2 * 1024 * 1024]


def _snapshot(
    repo: Repo, rev: str, max_files: int
) -> tuple[set[str], set[tuple[str, str]], set[tuple[str, ...]], bool]:
    paths, truncated = _source_files_at(repo, rev, max_files)
    texts: dict[str, str] = {}
    file_map: dict[str, FileInfo] = {}
    for p in paths:
        text = _blob_text(repo, rev, p)
        if text is None or "\x00" in text[:8192]:
            continue
        texts[p] = text
        ext = "." + p.rsplit(".", 1)[-1].lower() if "." in p else ""
        language = _language(ext)
        if language:
            file_map[p] = FileInfo(relative_path=p, language=language, is_source=True)

    source_roots = detect_python_source_roots(file_map)
    tsconfig = TsConfig()
    edges: set[tuple[str, str]] = set()

    for path, text in texts.items():
        lang = file_map.get(path)
        if not lang:
            continue
        result = parse_source(language=lang.language, path=path, text=text)
        if result.parse_status not in ("success", "partial", "ok"):
            continue
        for imp in result.imports:
            if lang.language == "python":
                resolution = resolve_python(
                    source_path=path,
                    module=imp.module,
                    level=imp.level,
                    imported_names=imp.imported_names,
                    import_kind=imp.import_kind,
                    files=file_map,
                    source_roots=source_roots,
                )
            else:
                resolution = resolve_js_ts(
                    source_path=path,
                    specifier=imp.raw_specifier,
                    files=file_map,
                    tsconfig=tsconfig,
                    is_type_only=imp.is_type_only,
                    is_dynamic=imp.is_dynamic,
                    import_kind=imp.import_kind,
                )
            if resolution.status == RESOLVED_LOCAL and resolution.target_path:
                edges.add((path, resolution.target_path))

    cycles = {tuple(sorted(c)) for c in find_cycles(sorted(edges))}
    return set(file_map), edges, cycles, truncated


def _language(ext: str) -> str | None:
    mapping = {
        ".py": "python", ".pyi": "python",
        ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "jsx",
        ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx",
    }
    return mapping.get(ext.lower())


def compare_architecture(repo: Repo, base: str, head: str, max_files: int = MAX_REVISION_FILES) -> ArchitectureDelta:
    base_nodes, base_edges, base_cycles, base_truncated = _snapshot(repo, base, max_files)
    head_nodes, head_edges, head_cycles, head_truncated = _snapshot(repo, head, max_files)

    return ArchitectureDelta(
        base=base,
        head=head,
        added_nodes=sorted(head_nodes - base_nodes),
        removed_nodes=sorted(base_nodes - head_nodes),
        added_edges=[list(e) for e in sorted(head_edges - base_edges)],
        removed_edges=[list(e) for e in sorted(base_edges - head_edges)],
        new_cycles=[list(c) for c in sorted(head_cycles - base_cycles)],
        removed_cycles=[list(c) for c in sorted(base_cycles - head_cycles)],
        analyzed_base_files=len(base_nodes),
        analyzed_head_files=len(head_nodes),
        truncated=base_truncated or head_truncated,
        limitations=LIMITATIONS,
    )
