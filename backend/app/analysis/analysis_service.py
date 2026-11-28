"""Analysis pipeline: parse symbols/imports, resolve dependencies, persist."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.analysis.complexity import FunctionMetricData, function_metrics
from app.database.engine import session_scope
from app.models.dependency import Dependency
from app.models.external_dependency import ExternalDependency
from app.models.file import FileModel
from app.models.health import FileMetric, FunctionMetric
from app.models.import_ import ImportModel
from app.models.repository import Repository
from app.models.symbol import Symbol
from app.parsers.base import ImportInfo, ParseResult
from app.parsers.registry import parse_source
from app.resolver.base import (
    AMBIGUOUS,
    BUILTIN,
    EXTERNAL,
    RESOLVED_LOCAL,
    UNRESOLVED,
    FileInfo,
    Resolution,
)
from app.resolver.js_ts_resolver import resolve_js_ts
from app.resolver.python_resolver import detect_python_source_roots, resolve_python
from app.resolver.tsconfig import TsConfig, read_tsconfig
from app.scanner.security import safe_resolve

MAX_PARSE_BYTES = 2 * 1024 * 1024

PYTHON_LANGUAGES = frozenset({"python"})
JS_TS_LANGUAGES = frozenset({"javascript", "jsx", "typescript", "tsx"})
SUPPORTED = PYTHON_LANGUAGES | JS_TS_LANGUAGES

REL_IMPORTS = "imports"
REL_REEXPORTS = "reexports"
REL_DYNAMIC = "dynamic_import"
REL_TYPE_IMPORT = "type_import"


@dataclass
class ParsedFile:
    file_id: str
    relative_path: str
    language: str
    result: ParseResult
    functions: list[FunctionMetricData] | None = None
    loc: int = 0


def analyze_repository(repository_id: str) -> dict[str, int]:
    """Parse all supported source files, resolve local deps, persist. Returns counts."""
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            return {}
        root = Path(repo.root_path).resolve()
        max_size = _max_file_size(repo)

        files = session.scalars(
            select(FileModel).where(FileModel.repository_id == repository_id).order_by(FileModel.relative_path)
        ).all()

        file_map: dict[str, FileInfo] = {
            f.relative_path.replace("\\", "/"): FileInfo(
                relative_path=f.relative_path.replace("\\", "/"),
                language=f.language or "unknown",
                is_source=f.is_source,
            )
            for f in files
        }

        file_id_by_path = {f.relative_path.replace("\\", "/"): f.id for f in files}
        source_roots = detect_python_source_roots(file_map)
        tsconfig = read_tsconfig(root)

        parsed_files: list[ParsedFile] = []
        parse_failed = 0
        parsed_count = 0
        unsupported_count = 0

        for f in files:
            rel = f.relative_path.replace("\\", "/")
            if f.is_binary or f.language not in SUPPORTED or not f.is_source:
                if f.language not in SUPPORTED and f.is_source:
                    unsupported_count += 1
                continue
            text = _read_text(root, rel, max_size)
            if text is None:
                parse_failed += 1
                _set_parse_status(session, f, "error", "could not read file as UTF-8 text")
                continue
            result = parse_source(language=f.language, path=rel, text=text)
            if result.parse_status == "error":
                parse_failed += 1
            elif result.parse_status in ("ok", "partial"):
                parsed_count += 1
            _set_parse_status(session, f, result.parse_status, "; ".join(result.parse_errors)[:2000])
            functions = function_metrics(f.language or "", rel, text)
            loc = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
            parsed_files.append(
                ParsedFile(
                    file_id=f.id,
                    relative_path=rel,
                    language=f.language or "unknown",
                    result=result,
                    functions=functions,
                    loc=loc,
                )
            )

        _clear_analysis(session, repository_id, [f.id for f in files])

        # symbols
        for pf in parsed_files:
            _persist_symbols(session, pf)

        # imports + resolution + dependencies + externals
        unresolved = 0
        external = 0
        edges = 0
        import_counts: dict[str, int] = {}
        dep_counts: dict[str, int] = {}
        records: list[tuple[ParsedFile, ImportInfo, str, Resolution, str]] = []

        # First pass: extract evidence and add all imports (one flush overall).
        for pf in parsed_files:
            for imp in pf.result.imports:
                imp_id = str(uuid.uuid4())
                resolution = _resolve(pf, imp.raw_specifier, imp, file_map, source_roots, tsconfig)
                status = resolution.status
                if status == RESOLVED_LOCAL:
                    edges += 1
                elif status in (EXTERNAL, BUILTIN):
                    external += 1
                elif status in (UNRESOLVED, AMBIGUOUS):
                    unresolved += 1

                session.add(
                    ImportModel(
                        id=imp_id,
                        repository_id=repository_id,
                        source_file_id=pf.file_id,
                        raw_specifier=imp.raw_specifier,
                        imported_names_json=json.dumps(imp.imported_names, ensure_ascii=False),
                        alias=imp.alias,
                        import_kind=imp.import_kind,
                        line=imp.line,
                        column=imp.column,
                        evidence_text=imp.evidence_text,
                        adapter=imp.adapter,
                        is_relative=imp.is_relative,
                        is_dynamic=imp.is_dynamic,
                        is_type_only=imp.is_type_only,
                        resolution_status=status,
                        resolution_reason=resolution.reason,
                        target_file_id=file_id_by_path.get(resolution.target_path or "") if status == RESOLVED_LOCAL else None,
                        candidates_json=json.dumps(resolution.candidates, ensure_ascii=False),
                        confidence=resolution.confidence,
                    )
                )
                import_counts[pf.file_id] = import_counts.get(pf.file_id, 0) + 1
                records.append((pf, imp, imp_id, resolution, status))

        session.flush()

        # Second pass: FK-referencing rows now that imports exist.
        for pf, imp, imp_id, resolution, status in records:
            if status == RESOLVED_LOCAL and resolution.target_path:
                target_id = file_id_by_path.get(resolution.target_path)
                if target_id:
                    session.add(
                        Dependency(
                            id=str(uuid.uuid4()),
                            repository_id=repository_id,
                            source_file_id=pf.file_id,
                            target_file_id=target_id,
                            import_id=imp_id,
                            relationship_type=resolution.relationship_type,
                            confidence=resolution.confidence,
                            line=imp.line,
                            evidence_text=imp.evidence_text,
                            adapter=imp.adapter,
                        )
                    )
                    dep_counts[pf.file_id] = dep_counts.get(pf.file_id, 0) + 1
                    dep_counts[target_id] = dep_counts.get(target_id, 0) + 1
            elif status in (EXTERNAL, BUILTIN):
                session.add(
                    ExternalDependency(
                        id=str(uuid.uuid4()),
                        repository_id=repository_id,
                        source_file_id=pf.file_id,
                        import_id=imp_id,
                        package_name=resolution.package_name or imp.raw_specifier,
                        is_builtin=(status == BUILTIN),
                        relationship_type=resolution.relationship_type,
                    )
                )

        # code health metrics
        complex_count = 0
        for pf in parsed_files:
            functions = pf.functions or []
            if functions:
                session.add(
                    FileMetric(
                        id=str(uuid.uuid4()),
                        repository_id=repository_id,
                        file_id=pf.file_id,
                        loc=pf.loc,
                        function_count=sum(1 for m in functions if m.kind in ("function", "async_function", "method", "arrow_function", "function_expression", "generator_function_declaration")),
                        class_count=sum(1 for s in pf.result.symbols if s.symbol_type == "class"),
                        import_count=import_counts.get(pf.file_id, 0),
                        dependency_count=dep_counts.get(pf.file_id, 0),
                        max_cyclomatic=max((m.cyclomatic for m in functions), default=0),
                        max_nesting=max((m.nesting for m in functions), default=0),
                    )
                )
            for m in functions:
                if m.cyclomatic > 10 or m.length > 100:
                    complex_count += 1
                session.add(
                    FunctionMetric(
                        id=str(uuid.uuid4()),
                        repository_id=repository_id,
                        file_id=pf.file_id,
                        symbol_id=None,
                        name=m.name,
                        qualified_name=m.qualified_name,
                        start_line=m.start_line,
                        end_line=m.end_line,
                        length=m.length,
                        cyclomatic=m.cyclomatic,
                        nesting=m.nesting,
                        kind=m.kind,
                    )
                )

        session.commit()

    return {
        "complex_functions": complex_count,
        "parsed": parsed_count,
        "failed": parse_failed,
        "unsupported": unsupported_count,
        "unresolved": unresolved,
        "external": external,
        "edges": edges,
        "symbols": sum(len(p.result.symbols) for p in parsed_files),
        "imports": sum(len(p.result.imports) for p in parsed_files),
    }


def _max_file_size(repo: Repository) -> int:
    try:
        data = json.loads(repo.settings_json or "{}")
        return int(data.get("max_file_size_bytes", MAX_PARSE_BYTES))
    except (json.JSONDecodeError, ValueError, TypeError):
        return MAX_PARSE_BYTES


def _read_text(root: Path, relative_path: str, max_size: int) -> str | None:
    try:
        target = safe_resolve(root, relative_path)
        raw = target.read_bytes()
    except OSError:
        return None
    if len(raw) > max_size:
        raw = raw[:max_size]
    if b"\x00" in raw[:8192]:
        return None
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.decode("utf-8", errors="replace")


def _set_parse_status(session: Session, f: FileModel, status: str, _error: str | None) -> None:
    f.parse_status = status


def _clear_analysis(session: Session, repository_id: str, file_ids: list[str]) -> None:
    session.execute(delete(Dependency).where(Dependency.repository_id == repository_id))
    session.execute(delete(ExternalDependency).where(ExternalDependency.repository_id == repository_id))
    session.execute(delete(ImportModel).where(ImportModel.repository_id == repository_id))
    session.execute(delete(FunctionMetric).where(FunctionMetric.repository_id == repository_id))
    session.execute(delete(FileMetric).where(FileMetric.repository_id == repository_id))
    if file_ids:
        session.execute(delete(Symbol).where(Symbol.file_id.in_(file_ids)))
    session.flush()


def _persist_symbols(session: Session, pf: ParsedFile) -> None:
    pending: list[Symbol] = []
    sym_id_by_qual: dict[str, str] = {}

    for s in pf.result.symbols:
        sid = str(uuid.uuid4())
        sym = Symbol(
            id=sid,
            file_id=pf.file_id,
            name=s.name,
            qualified_name=s.qualified_name,
            symbol_type=s.symbol_type,
            start_line=s.start_line,
            end_line=s.end_line,
            parent_symbol_id=None,
            is_exported=s.is_exported,
            visibility=s.visibility,
            decorators_json=json.dumps(s.decorators, ensure_ascii=False),
        )
        pending.append(sym)
        sym_id_by_qual[s.qualified_name] = sid

    # Parent linkage uses generated IDs, so no intermediate flush is needed.
    for s, sym in zip(pf.result.symbols, pending, strict=False):
        if s.parent_qualified_name and s.parent_qualified_name in sym_id_by_qual:
            sym.parent_symbol_id = sym_id_by_qual[s.parent_qualified_name]
    session.add_all(pending)


def _resolve(
    pf: ParsedFile,
    raw_specifier: str,
    imp: ImportInfo,
    file_map: dict[str, FileInfo],
    source_roots: list[str],
    tsconfig: TsConfig,
) -> Resolution:
    if pf.language in PYTHON_LANGUAGES:
        return resolve_python(
            source_path=pf.relative_path,
            module=imp.module,
            level=imp.level,
            imported_names=imp.imported_names,
            import_kind=imp.import_kind,
            files=file_map,
            source_roots=source_roots,
        )
    return resolve_js_ts(
        source_path=pf.relative_path,
        specifier=raw_specifier,
        files=file_map,
        tsconfig=tsconfig,
        is_type_only=imp.is_type_only,
        is_dynamic=imp.is_dynamic,
        import_kind=imp.import_kind,
    )
