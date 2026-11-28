"""Analysis pipeline: parse, resolve, build evidence, persist.

Every count returned here is derived from data written in the same
transaction. Unresolved and external imports never become dependency edges.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.analysis.complexity import FunctionMetricData, function_metrics
from app.analysis.manifests import build_manifest_index
from app.analysis.plan import build_plan
from app.database.engine import session_scope
from app.models.analysis_error import AnalysisError
from app.models.analysis_run import AnalysisRun
from app.models.dependency import Dependency
from app.models.dependency_cycle import DependencyCycle
from app.models.external_dependency import ExternalDependency
from app.models.file import FileModel
from app.models.health import FileMetric, FunctionMetric
from app.models.import_ import ImportModel
from app.models.repository import Repository
from app.models.symbol import Symbol
from app.parsers.base import (
    PARSE_STATUS_FAILED,
    PARSE_STATUS_PARTIAL,
    PARSE_STATUS_SKIPPED,
    PARSE_STATUS_SUCCESS,
    PARSE_STATUS_UNSUPPORTED,
    ImportBinding,
    ImportInfo,
    ParseResult,
)
from app.parsers.registry import parse_source
from app.resolver.base import (
    EXTERNAL_DECLARED,
    RESOLVED_LOCAL,
    STANDARD_LIBRARY,
    FileInfo,
    Resolution,
)
from app.resolver.js_ts_resolver import resolve_js_ts
from app.resolver.python_resolver import detect_python_source_roots, resolve_python
from app.resolver.tsconfig import TsConfigIndex
from app.scanner.classifier import is_code_language
from app.scanner.security import safe_resolve

MAX_PARSE_BYTES = 2 * 1024 * 1024
MAX_ERRORS_PER_FILE = 50

PYTHON_LANGUAGES = frozenset({"python"})
JS_TS_LANGUAGES = frozenset({"javascript", "jsx", "typescript", "tsx"})
SUPPORTED = PYTHON_LANGUAGES | JS_TS_LANGUAGES

REL_IMPORTS = "imports"
REL_REEXPORTS = "reexports"
REL_DYNAMIC = "dynamic_import"
REL_TYPE_IMPORT = "type_import"

LIMITATIONS = [
    "Static analysis only: reflection, generated code and computed import strings cannot be proven.",
    "Unresolved and external imports are recorded as evidence but never create local graph edges.",
    "A cycle describes a structural loop in the static dependency graph, not a runtime failure.",
]


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class ParsedFile:
    file_id: str
    relative_path: str
    language: str
    result: ParseResult
    functions: list[FunctionMetricData] | None = None
    loc: int = 0


def analyze_repository(
    repository_id: str,
    *,
    run_id: str | None = None,
    mode: str = "full",
    cancel_event: threading.Event | None = None,
    progress_cb: Any = None,
) -> dict[str, Any]:
    """Parse all eligible source files and persist a coherent analysis snapshot."""
    def progress(update: dict[str, Any]) -> None:
        if progress_cb is not None:
            progress_cb({"stage": "PARSING", **update})

    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            return {}
        root = Path(repo.root_path).resolve()
        max_size = _max_file_size(repo)

        files = session.scalars(
            select(FileModel).where(FileModel.repository_id == repository_id).order_by(FileModel.relative_path)
        ).all()

        file_map: dict[str, FileInfo] = {}
        file_id_by_path: dict[str, str] = {}
        for f in files:
            rel = f.relative_path.replace("\\", "/")
            file_map[rel] = FileInfo(relative_path=rel, language=f.language or "unknown", is_source=f.is_source)
            file_id_by_path[rel] = f.id

        manifest_index = build_manifest_index(root, file_map)
        source_roots = detect_python_source_roots(file_map, configured=manifest_index.python_source_roots)
        tsconfig_index = TsConfigIndex.build(root, file_map)
        paths_by_language: dict[str, int] = {}

        plan = build_plan(files, mode=mode)
        eligible = plan.files_to_parse
        progress({"files_total": len(eligible), "files_processed": 0})

        parsed_files: list[ParsedFile] = []
        parse_errors: list[tuple[FileModel, str, int, int, str]] = []
        unsupported_count = len(plan.unsupported)
        skipped_count = len(plan.skipped)

        for f in plan.unsupported:
            f.parse_status = PARSE_STATUS_UNSUPPORTED
            f.analysis_state = "unsupported"
        for f in plan.skipped:
            f.parse_status = PARSE_STATUS_SKIPPED
            f.analysis_state = "skipped"
            f.parser_version = None

        for index, f in enumerate(eligible):
            if cancel_event is not None and cancel_event.is_set():
                raise AnalysisCancelled()
            rel = f.relative_path.replace("\\", "/")
            text = _read_text(root, rel, max_size)
            if text is None:
                reason = "file is too large or unreadable" if (root / rel).exists() else "file disappeared during analysis"
                f.parse_status = PARSE_STATUS_SKIPPED
                f.analysis_state = "skipped"
                f.parser_version = None
                skipped_count += 1
                parse_errors.append((f, "read_error", 0, 0, reason))
                continue
            result = parse_source(language=f.language, path=rel, text=text)
            if result.parse_status == PARSE_STATUS_SUCCESS:
                paths_by_language[f.language or "unknown"] = paths_by_language.get(f.language or "unknown", 0) + 1
            functions = function_metrics(f.language or "", rel, text) if result.parse_status in {PARSE_STATUS_SUCCESS, PARSE_STATUS_PARTIAL} else []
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
            f.parse_status = result.parse_status
            f.parser_version = result.parser_version
            f.analyzed_content_hash = f.content_hash
            f.analysis_state = {
                PARSE_STATUS_SUCCESS: "current",
                PARSE_STATUS_PARTIAL: "current",
                PARSE_STATUS_FAILED: "failed",
                PARSE_STATUS_SKIPPED: "skipped",
                PARSE_STATUS_UNSUPPORTED: "unsupported",
            }.get(result.parse_status, "pending")
            for issue in result.issues[:MAX_ERRORS_PER_FILE]:
                parse_errors.append((f, issue.code or issue.severity, issue.line, issue.column, issue.message))
            if (index + 1) % 25 == 0 or index + 1 == len(eligible):
                progress({"stage": "PARSING", "files_processed": index + 1})

        _clear_analysis(
            session,
            repository_id,
            run_id,
            scope_ids=plan.changed_ids,
            full=(mode == "full"),
        )

        # Symbols: only changed files are reparsed; unchanged files keep theirs.
        for pf in parsed_files:
            if pf.result.parse_status in {PARSE_STATUS_SUCCESS, PARSE_STATUS_PARTIAL}:
                _persist_symbols(session, repository_id, pf)

        # Import records from unchanged files are reused, then re-resolved
        # against the current repository index (new/deleted files, manifests).
        resolution_inputs: list[tuple[ParsedFile, ImportInfo, str]] = []
        for pf in parsed_files:
            for imp in pf.result.imports:
                imp_id = str(uuid.uuid4())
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
                        parser_version=imp.parser_version or pf.result.parser_version,
                        is_relative=imp.is_relative,
                        is_dynamic=imp.is_dynamic,
                        is_type_only=imp.is_type_only,
                        module=imp.module,
                        level=imp.level,
                        resolution_status="unresolved",
                        candidates_json="[]",
                        bindings_json=json.dumps([asdict(b) for b in imp.bindings], ensure_ascii=False),
                    )
                )
                resolution_inputs.append((pf, imp, imp_id))
            progress({"stage": "IMPORT_EXTRACTION", "files_processed": len(parsed_files)})

        unchanged_ids = {f.id for f in plan.unchanged_files}
        if unchanged_ids:
            path_by_id = {f.id: f.relative_path.replace("\\", "/") for f in files}
            language_by_id = {f.id: f.language or "unknown" for f in files}
            existing = session.scalars(
                select(ImportModel).where(
                    ImportModel.repository_id == repository_id,
                    ImportModel.source_file_id.in_(unchanged_ids),
                )
            ).all()
            for row in existing:
                info = _import_info_from_row(row)
                pf = ParsedFile(
                    file_id=row.source_file_id,
                    relative_path=path_by_id.get(row.source_file_id, ""),
                    language=language_by_id.get(row.source_file_id, "unknown"),
                    result=ParseResult(language=language_by_id.get(row.source_file_id, "unknown")),
                )
                resolution_inputs.append((pf, info, row.id))

        session.flush()

        # Imports, resolution, edges and external records.
        resolved_local = 0
        external_declared = 0
        standard_library = 0
        unresolved = 0
        dynamic = 0
        import_count = len(resolution_inputs)
        records: list[tuple[ParsedFile, ImportInfo, str, Resolution]] = []

        for pf, imp, imp_id in resolution_inputs:
            resolution = _resolve(pf, imp, file_map, source_roots, tsconfig_index, manifest_index)
            status = resolution.status
            targets = [
                file_id_by_path[path]
                for path in (resolution.target_paths or ([resolution.target_path] if resolution.target_path else []))
                if path in file_id_by_path
            ]
            if status == RESOLVED_LOCAL:
                resolved_local += 1
            elif status == EXTERNAL_DECLARED:
                external_declared += 1
            elif status == STANDARD_LIBRARY:
                standard_library += 1
            else:
                unresolved += 1
            if imp.is_dynamic:
                dynamic += 1

            import_row = session.get(ImportModel, imp_id)
            if import_row is not None:
                import_row.resolution_status = status
                import_row.resolution_reason = resolution.reason
                import_row.resolution_method = resolution.resolution_method
                import_row.declared_in = resolution.declared_in
                import_row.target_file_id = targets[0] if len(targets) == 1 else None
                import_row.target_paths_json = json.dumps(
                    resolution.target_paths or ([resolution.target_path] if resolution.target_path else []),
                    ensure_ascii=False,
                )
                import_row.candidates_json = json.dumps(resolution.candidates, ensure_ascii=False)
                import_row.confidence = resolution.confidence
            records.append((pf, imp, imp_id, resolution))
        progress({"stage": "DEPENDENCY_RESOLUTION", "files_processed": len(resolution_inputs)})

        session.flush()

        for pf, imp, imp_id, resolution in records:
            targets = [
                file_id_by_path[path]
                for path in (resolution.target_paths or ([resolution.target_path] if resolution.target_path else []))
                if path in file_id_by_path
            ]
            if resolution.status == RESOLVED_LOCAL:
                for target_id in dict.fromkeys(targets):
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
            elif resolution.status in {EXTERNAL_DECLARED, STANDARD_LIBRARY}:
                session.add(
                    ExternalDependency(
                        id=str(uuid.uuid4()),
                        repository_id=repository_id,
                        source_file_id=pf.file_id,
                        import_id=imp_id,
                        package_name=resolution.package_name or imp.raw_specifier,
                        is_builtin=(resolution.status == STANDARD_LIBRARY),
                        relationship_type=resolution.relationship_type,
                        declared=(resolution.status == EXTERNAL_DECLARED),
                        declared_in=resolution.declared_in,
                    )
                )

        # Health metrics.
        for pf in parsed_files:
            functions = pf.functions or []
            if functions:
                session.add(
                    FileMetric(
                        id=str(uuid.uuid4()),
                        repository_id=repository_id,
                        file_id=pf.file_id,
                        loc=pf.loc,
                        function_count=sum(
                            1 for m in functions
                            if m.kind in {
                                "function", "async_function", "method", "arrow_function",
                                "function_expression", "generator_function_declaration",
                            }
                        ),
                        class_count=sum(1 for s in pf.result.symbols if s.symbol_type in {"class", "abstract_class"}),
                        import_count=sum(1 for i in pf.result.imports),
                        dependency_count=0,
                        max_cyclomatic=max((m.cyclomatic for m in functions), default=0),
                        max_nesting=max((m.nesting for m in functions), default=0),
                    )
                )
            for m in functions:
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

        # Structured errors and cycles.
        for file_model, error_type, line, column, message in parse_errors:
            session.add(
                AnalysisError(
                    id=str(uuid.uuid4()),
                    repository_id=repository_id,
                    run_id=run_id or "",
                    file_id=file_model.id,
                    stage="parsing",
                    severity="error",
                    error_type=error_type,
                    message=message[:2000],
                    line=line,
                    column=column,
                    created_at=_now(),
                )
            )

        # Autoflush is disabled; pending inserts must be flushed before queries
        # that derive report counts.
        session.flush()
        deps = session.scalars(select(Dependency).where(Dependency.repository_id == repository_id)).all()
        path_by_file_id = {f.id: f.relative_path.replace("\\", "/") for f in files}
        edges = [
            (path_by_file_id.get(d.source_file_id, d.source_file_id),
             path_by_file_id.get(d.target_file_id, d.target_file_id))
            for d in deps
        ]
        cycle_groups = _build_cycle_groups(edges, path_by_file_id)
        if run_id:
            for group in cycle_groups:
                session.add(
                    DependencyCycle(
                        id=str(uuid.uuid4()),
                        repository_id=repository_id,
                        run_id=run_id,
                        cycle_key="|".join(group["members"]),
                        members_json=json.dumps(group["members"], ensure_ascii=False),
                        member_file_ids_json=json.dumps(group["member_file_ids"], ensure_ascii=False),
                        internal_edges_json=json.dumps(group["internal_edges"], ensure_ascii=False),
                        edge_count=group["edge_count"],
                        detection_status="structural",
                        created_at=_now(),
                    )
                )

        symbol_total = len(
            session.scalars(
                select(Symbol.id)
                .join(FileModel, FileModel.id == Symbol.file_id)
                .where(FileModel.repository_id == repository_id)
            ).all()
        )

        eligible_all = [
            f for f in files if not f.is_binary and f.language in SUPPORTED and f.is_source
        ]
        language_counts: dict[str, int] = {}
        for f in eligible_all:
            language_counts[f.language or "unknown"] = language_counts.get(f.language or "unknown", 0) + 1
        report: dict[str, Any] = {
            "schema_version": 2,
            "repository_id": repository_id,
            "mode": mode,
            "indexed_files": len(files),
            "code_files": sum(1 for f in files if is_code_language(f.language)),
            "eligible_files": len(eligible_all),
            "parsed": sum(1 for f in eligible_all if f.parse_status == PARSE_STATUS_SUCCESS),
            "partial": sum(1 for f in eligible_all if f.parse_status == PARSE_STATUS_PARTIAL),
            "failed": sum(1 for f in eligible_all if f.parse_status == PARSE_STATUS_FAILED),
            "parsed_this_run": len(parsed_files),
            "unchanged_files": len(plan.unchanged_files),
            "unsupported": unsupported_count,
            "skipped": skipped_count,
            "symbols": symbol_total,
            "imports": import_count,
            "resolved_local": resolved_local,
            "external_declared": external_declared,
            "standard_library": standard_library,
            "unresolved": unresolved,
            "dynamic": dynamic,
            "edges": len(deps),
            "cycles": len(cycle_groups),
            "files_with_cycles": len({m for g in cycle_groups for m in g["members"]}),
            "parse_errors": len(parse_errors),
            "languages": language_counts,
            "parser_versions": sorted({p.result.parser_version for p in parsed_files}),
            "limitations": LIMITATIONS,
        }
        if run_id:
            run = session.get(AnalysisRun, run_id)
            if run is not None:
                run.report_json = json.dumps(report, separators=(",", ":"), ensure_ascii=False)
                run.stats_json = json.dumps(report, separators=(",", ":"), ensure_ascii=False)
                run.stage = "COMPLETED"
        session.commit()

    return report


class AnalysisCancelled(RuntimeError):
    """Raised when cancellation is requested mid-analysis."""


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
    except (OSError, ValueError):
        return None
    if len(raw) > max_size or b"\x00" in raw[:8192]:
        return None
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.decode("utf-8", errors="replace")


def _clear_analysis(
    session: Session,
    repository_id: str,
    run_id: str | None,
    *,
    scope_ids: set[str] | None = None,
    full: bool = True,
) -> None:
    """Remove analysis evidence in scope. Dependency edges are always rebuilt."""
    session.execute(delete(Dependency).where(Dependency.repository_id == repository_id))
    session.execute(delete(ExternalDependency).where(ExternalDependency.repository_id == repository_id))
    if full:
        session.execute(delete(ImportModel).where(ImportModel.repository_id == repository_id))
        session.execute(delete(FunctionMetric).where(FunctionMetric.repository_id == repository_id))
        session.execute(delete(FileMetric).where(FileMetric.repository_id == repository_id))
        session.execute(delete(Symbol).where(Symbol.repository_id == repository_id))
    elif scope_ids:
        session.execute(delete(ImportModel).where(ImportModel.source_file_id.in_(scope_ids)))
        session.execute(delete(FunctionMetric).where(FunctionMetric.file_id.in_(scope_ids)))
        session.execute(delete(FileMetric).where(FileMetric.file_id.in_(scope_ids)))
        session.execute(delete(Symbol).where(Symbol.file_id.in_(scope_ids)))
    if run_id:
        session.execute(delete(AnalysisError).where(AnalysisError.run_id == run_id))
        session.execute(delete(DependencyCycle).where(DependencyCycle.run_id == run_id))
    session.flush()


def _import_info_from_row(row: ImportModel) -> ImportInfo:
    raw_bindings = json.loads(row.bindings_json or "[]")
    bindings = [
        ImportBinding(
            imported=str(item.get("imported", "")),
            local=str(item.get("local", "")),
            kind=str(item.get("kind", "named")),
            type_only=bool(item.get("type_only", False)),
        )
        for item in raw_bindings
        if isinstance(item, dict)
    ]
    return ImportInfo(
        raw_specifier=row.raw_specifier,
        imported_names=json.loads(row.imported_names_json or "[]"),
        alias=row.alias,
        import_kind=row.import_kind,
        line=row.line,
        column=row.column,
        evidence_text=row.evidence_text,
        adapter=row.adapter,
        parser_version=row.parser_version,
        is_relative=bool(row.is_relative),
        is_dynamic=bool(row.is_dynamic),
        is_type_only=bool(row.is_type_only),
        module=row.module,
        level=row.level,
        bindings=bindings,
    )


def _persist_symbols(session: Session, repository_id: str, pf: ParsedFile) -> None:
    pending: list[Symbol] = []
    id_by_qual: dict[str, str] = {}
    for info in pf.result.symbols:
        sid = str(uuid.uuid4())
        pending.append(
            Symbol(
                id=sid,
                repository_id=repository_id,
                file_id=pf.file_id,
                name=info.name,
                qualified_name=info.qualified_name,
                symbol_type=info.symbol_type,
                start_line=info.start_line,
                end_line=info.end_line,
                is_exported=info.is_exported,
                visibility=info.visibility,
                decorators_json=json.dumps(info.decorators, ensure_ascii=False),
                export_kind=info.export_kind,
                metadata_json=json.dumps(info.metadata, ensure_ascii=False),
                language=pf.language,
            )
        )
        id_by_qual.setdefault(info.qualified_name, sid)
    for info, symbol in zip(pf.result.symbols, pending, strict=False):
        if info.parent_qualified_name and info.parent_qualified_name in id_by_qual:
            symbol.parent_symbol_id = id_by_qual[info.parent_qualified_name]
    session.add_all(pending)


def _resolve(
    pf: ParsedFile,
    imp: ImportInfo,
    file_map: dict[str, FileInfo],
    source_roots: list[str],
    tsconfig_index: TsConfigIndex,
    manifest_index: Any,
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
            manifest_index=manifest_index,
        )
    return resolve_js_ts(
        source_path=pf.relative_path,
        specifier=imp.raw_specifier,
        files=file_map,
        tsconfig=tsconfig_index,
        manifest_index=manifest_index,
        is_type_only=imp.is_type_only,
        is_dynamic=imp.is_dynamic,
        import_kind=imp.import_kind,
    )


def _build_cycle_groups(
    edges: list[tuple[str, str]],
    path_by_file_id: dict[str, str],
) -> list[dict[str, Any]]:
    from app.graph.cycles import find_cycles

    groups = find_cycles(edges)
    edge_set = set(edges)
    id_by_path = {path: file_id for file_id, path in path_by_file_id.items()}
    result: list[dict[str, Any]] = []
    for members in groups:
        member_set = set(members)
        internal = sorted(
            (source, target)
            for source, target in edge_set
            if source in member_set and target in member_set
        )
        result.append(
            {
                "members": members,
                "member_file_ids": [id_by_path[path] for path in members if path in id_by_path],
                "internal_edges": [
                    {"source": source, "target": target} for source, target in internal
                ],
                "edge_count": len(internal),
            }
        )
    return result
