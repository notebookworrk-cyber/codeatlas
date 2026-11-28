"""Dependency, symbol, import, cycle, and analysis summary API."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.analysis_job_service import analysis_status, cancel_analysis, start_analysis
from app.analysis.job_manager import JOB_MANAGER
from app.core.errors import AppError
from app.database.engine import session_scope
from app.graph.cycles import find_cycles
from app.models.analysis_error import AnalysisError
from app.models.analysis_run import AnalysisRun
from app.models.dependency import Dependency
from app.models.dependency_cycle import DependencyCycle
from app.models.external_dependency import ExternalDependency
from app.models.file import FileModel
from app.models.import_ import ImportModel
from app.models.symbol import Symbol
from app.schemas.analysis import (
    AnalysisErrorOut,
    AnalysisRunDetail,
    AnalysisStartRequest,
    AnalysisStartResponse,
    AnalysisStatus,
    AnalysisSummary,
    CycleGroup,
    DependencyOut,
    ExternalDependencyOut,
    ImportOut,
    SymbolOut,
)
from app.services.file_service import get_file
from app.services.repository_service import get_repository

router = APIRouter(prefix="/api/repositories", tags=["analysis"])

_SSE_TERMINAL = {"done", "cancelled", "error"}


@router.post("/{repository_id}/analysis", response_model=AnalysisStartResponse, status_code=202)
def start_analysis_endpoint(repository_id: str, payload: AnalysisStartRequest) -> AnalysisStartResponse:
    run_id = start_analysis(repository_id, mode=payload.mode)
    return AnalysisStartResponse(run_id=run_id, repository_id=repository_id)


@router.get("/{repository_id}/analysis", response_model=AnalysisStatus)
def get_analysis_endpoint(repository_id: str) -> AnalysisStatus:
    return analysis_status(repository_id)


@router.post("/{repository_id}/analysis/cancel", status_code=202)
def cancel_analysis_endpoint(repository_id: str) -> dict[str, bool]:
    return {"cancelled": cancel_analysis(repository_id)}


@router.get("/{repository_id}/analysis/events")
def analysis_events_endpoint(repository_id: str) -> StreamingResponse:
    job = JOB_MANAGER.active_job(repository_id)
    if job is None:
        raise AppError("no_active_analysis", "No active analysis to stream.", status_code=404)

    async def event_gen() -> AsyncIterator[str]:
        while True:
            event = await asyncio.to_thread(job.queue.get)
            data = json.dumps(event["data"], separators=(",", ":"), ensure_ascii=False, default=str)
            yield f"event: {event['event']}\ndata: {data}\n\n"
            if event["event"] in _SSE_TERMINAL:
                break

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{repository_id}/analysis/{run_id}", response_model=AnalysisRunDetail)
def get_analysis_run_endpoint(repository_id: str, run_id: str) -> AnalysisRunDetail:
    analysis_status(repository_id)  # validates repository registration
    with session_scope() as session:
        run = session.get(AnalysisRun, run_id)
        if run is None or run.repository_id != repository_id:
            raise AppError("analysis_run_not_found", "Analysis run not found.", status_code=404)
        errors = session.scalars(
            select(AnalysisError).where(AnalysisError.run_id == run_id).order_by(AnalysisError.line)
        ).all()
        cycles = session.scalars(select(DependencyCycle).where(DependencyCycle.run_id == run_id)).all()
        report: dict[str, Any] = {}
        try:
            loaded = json.loads(run.report_json or "{}")
            if isinstance(loaded, dict):
                report = loaded
        except json.JSONDecodeError:
            pass
        return AnalysisRunDetail(
            run_id=run.id,
            repository_id=repository_id,
            kind=run.kind,
            mode=run.mode,
            status=run.status,
            stage=run.stage,
            progress=json.loads(run.progress_json or "{}"),
            stats=json.loads(run.stats_json or "{}"),
            report=report,
            started_at=run.started_at,
            completed_at=run.completed_at,
            error=run.error,
            errors=[
                AnalysisErrorOut(
                    id=e.id,
                    file_id=e.file_id,
                    stage=e.stage,
                    severity=e.severity,
                    error_type=e.error_type,
                    message=e.message,
                    line=e.line,
                    column=e.column,
                )
                for e in errors
            ],
            cycles=[
                CycleGroup(
                    members=json.loads(c.members_json or "[]"),
                    size=len(json.loads(c.members_json or "[]")),
                    edge_count=c.edge_count,
                    detection_status=c.detection_status,
                    internal_edges=json.loads(c.internal_edges_json or "[]"),
                )
                for c in cycles
            ],
        )


def _path_map(session: Session, repository_id: str) -> dict[str, str]:
    rows = session.scalars(select(FileModel).where(FileModel.repository_id == repository_id)).all()
    return {f.id: f.relative_path.replace("\\", "/") for f in rows}


@router.get("/{repository_id}/symbols", response_model=list[SymbolOut])
def symbols_endpoint(
    repository_id: str,
    file_id: str | None = None,
    name: str | None = None,
    limit: int = Query(2000, ge=1, le=20000),
    offset: int = Query(0, ge=0),
) -> list[SymbolOut]:
    get_repository(repository_id)
    if file_id:
        get_file(repository_id, file_id)
    with session_scope() as session:
        stmt = select(Symbol).join(FileModel, FileModel.id == Symbol.file_id).where(FileModel.repository_id == repository_id)
        if file_id:
            stmt = stmt.where(Symbol.file_id == file_id)
        if name:
            stmt = stmt.where(Symbol.name.ilike(f"%{name}%"))
        rows = session.scalars(
            stmt.order_by(FileModel.relative_path, Symbol.start_line).limit(limit).offset(offset)
        ).all()
        return [_symbol_out(s) for s in rows]


@router.get("/{repository_id}/symbols/search", response_model=list[SymbolOut])
def symbol_search_endpoint(
    repository_id: str,
    q: str = Query(default="", max_length=200),
    symbol_type: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
) -> list[SymbolOut]:
    get_repository(repository_id)
    query = q.strip()
    if not query:
        return []
    with session_scope() as session:
        stmt = (
            select(Symbol)
            .join(FileModel, FileModel.id == Symbol.file_id)
            .where(
                FileModel.repository_id == repository_id,
                Symbol.name.ilike(f"%{query}%"),
            )
        )
        if symbol_type:
            stmt = stmt.where(Symbol.symbol_type == symbol_type)
        rows = session.scalars(stmt.order_by(Symbol.name).limit(limit)).all()
        return [_symbol_out(s) for s in rows]


@router.get("/{repository_id}/files/{file_id}/symbols", response_model=list[SymbolOut])
def file_symbols_endpoint(repository_id: str, file_id: str) -> list[SymbolOut]:
    get_file(repository_id, file_id)
    with session_scope() as session:
        rows = session.scalars(
            select(Symbol).where(Symbol.file_id == file_id).order_by(Symbol.start_line)
        ).all()
        return [_symbol_out(s) for s in rows]


@router.get("/{repository_id}/files/{file_id}/imports", response_model=list[ImportOut])
def file_imports_endpoint(repository_id: str, file_id: str) -> list[ImportOut]:
    get_file(repository_id, file_id)
    with session_scope() as session:
        paths = _path_map(session, repository_id)
        rows = session.scalars(
            select(ImportModel).where(ImportModel.source_file_id == file_id).order_by(ImportModel.line)
        ).all()
        return [_import_out(i, paths) for i in rows]


@router.get("/{repository_id}/files/{file_id}/dependencies", response_model=list[DependencyOut])
def file_dependencies_endpoint(
    repository_id: str,
    file_id: str,
    direction: str = Query("outgoing", pattern="^(outgoing|incoming|both)$"),
) -> list[DependencyOut]:
    get_file(repository_id, file_id)
    with session_scope() as session:
        paths = _path_map(session, repository_id)
        stmt = select(Dependency).where(Dependency.repository_id == repository_id)
        if direction == "outgoing":
            stmt = stmt.where(Dependency.source_file_id == file_id)
        elif direction == "incoming":
            stmt = stmt.where(Dependency.target_file_id == file_id)
        else:
            stmt = stmt.where((Dependency.source_file_id == file_id) | (Dependency.target_file_id == file_id))
        rows = session.scalars(stmt.order_by(Dependency.source_file_id, Dependency.line)).all()
        return [_dependency_out(d, paths) for d in rows]


@router.get("/{repository_id}/files/{file_id}/dependents", response_model=list[DependencyOut])
def file_dependents_endpoint(repository_id: str, file_id: str) -> list[DependencyOut]:
    return file_dependencies_endpoint(repository_id, file_id, direction="incoming")


@router.get("/{repository_id}/imports", response_model=list[ImportOut])
def imports_endpoint(
    repository_id: str,
    file_id: str | None = None,
    resolution_status: str | None = None,
    limit: int = Query(500, ge=1, le=5000),
    offset: int = Query(0, ge=0),
) -> list[ImportOut]:
    get_repository(repository_id)
    with session_scope() as session:
        paths = _path_map(session, repository_id)
        stmt = select(ImportModel).where(ImportModel.repository_id == repository_id)
        if file_id:
            stmt = stmt.where(ImportModel.source_file_id == file_id)
        if resolution_status:
            stmt = stmt.where(ImportModel.resolution_status == resolution_status)
        rows = session.scalars(
            stmt.order_by(ImportModel.source_file_id, ImportModel.line).limit(limit).offset(offset)
        ).all()
        return [_import_out(i, paths) for i in rows]


@router.get("/{repository_id}/dependencies", response_model=list[DependencyOut])
def dependencies_endpoint(
    repository_id: str,
    file_id: str | None = None,
    direction: str = Query("outgoing", pattern="^(outgoing|incoming|both)$"),
    limit: int = Query(1000, ge=1, le=10000),
    offset: int = Query(0, ge=0),
) -> list[DependencyOut]:
    get_repository(repository_id)
    with session_scope() as session:
        paths = _path_map(session, repository_id)
        stmt = select(Dependency).where(Dependency.repository_id == repository_id)
        if file_id:
            if direction == "outgoing":
                stmt = stmt.where(Dependency.source_file_id == file_id)
            elif direction == "incoming":
                stmt = stmt.where(Dependency.target_file_id == file_id)
            else:
                stmt = stmt.where((Dependency.source_file_id == file_id) | (Dependency.target_file_id == file_id))
        rows = session.scalars(
            stmt.order_by(Dependency.source_file_id, Dependency.line).limit(limit).offset(offset)
        ).all()
        return [_dependency_out(d, paths) for d in rows]


@router.get("/{repository_id}/external-dependencies", response_model=list[ExternalDependencyOut])
def external_endpoint(repository_id: str, file_id: str | None = None) -> list[ExternalDependencyOut]:
    get_repository(repository_id)
    with session_scope() as session:
        paths = _path_map(session, repository_id)
        stmt = select(ExternalDependency).where(ExternalDependency.repository_id == repository_id)
        if file_id:
            stmt = stmt.where(ExternalDependency.source_file_id == file_id)
        rows = session.scalars(stmt).all()
        return [
            ExternalDependencyOut(
                id=e.id,
                source_file_id=e.source_file_id,
                source_path=paths.get(e.source_file_id, ""),
                package_name=e.package_name,
                is_builtin=e.is_builtin,
                relationship_type=e.relationship_type,
                declared=e.declared,
                declared_in=e.declared_in,
            )
            for e in rows
        ]


@router.get("/{repository_id}/cycles", response_model=list[CycleGroup])
@router.get("/{repository_id}/dependencies/cycles", response_model=list[CycleGroup])
def cycles_endpoint(repository_id: str) -> list[CycleGroup]:
    get_repository(repository_id)
    with session_scope() as session:
        paths = _path_map(session, repository_id)
        run = session.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.repository_id == repository_id)
            .order_by(AnalysisRun.started_at.desc())
        ).first()
        stored: list[CycleGroup] = []
        if run is not None:
            rows = session.scalars(
                select(DependencyCycle).where(DependencyCycle.run_id == run.id).order_by(DependencyCycle.cycle_key)
            ).all()
            for row in rows:
                members = json.loads(row.members_json or "[]")
                stored.append(
                    CycleGroup(
                        members=members,
                        size=len(members),
                        member_file_ids=json.loads(row.member_file_ids_json or "[]"),
                        internal_edges=json.loads(row.internal_edges_json or "[]"),
                        edge_count=row.edge_count,
                        detection_status=row.detection_status,
                    )
                )
        if stored:
            return stored
        deps = session.scalars(select(Dependency).where(Dependency.repository_id == repository_id)).all()
        edges = [(paths.get(d.source_file_id, d.source_file_id), paths.get(d.target_file_id, d.target_file_id)) for d in deps]
        edge_set = set(edges)
        groups: list[CycleGroup] = []
        for members in find_cycles(edges):
            member_set = set(members)
            internal = sorted((s, t) for s, t in edge_set if s in member_set and t in member_set)
            groups.append(
                CycleGroup(
                    members=members,
                    size=len(members),
                    internal_edges=[{"source": s, "target": t} for s, t in internal],
                    edge_count=len(internal),
                )
            )
        return groups


@router.get("/{repository_id}/analysis-summary", response_model=AnalysisSummary)
def summary_endpoint(repository_id: str) -> AnalysisSummary:
    get_repository(repository_id)
    with session_scope() as session:
        run = session.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.repository_id == repository_id)
            .order_by(AnalysisRun.started_at.desc())
        ).first()
        report: dict[str, Any] = {}
        if run is not None and run.report_json:
            try:
                loaded = json.loads(run.report_json)
                if isinstance(loaded, dict):
                    report = loaded
            except json.JSONDecodeError:
                report = {}
        paths = _path_map(session, repository_id)
        deps = session.scalars(select(Dependency).where(Dependency.repository_id == repository_id)).all()
        edges = [(paths.get(d.source_file_id, d.source_file_id), paths.get(d.target_file_id, d.target_file_id)) for d in deps]
        cycles = find_cycles(edges)
        unresolved = int(
            session.scalar(
                select(func.count())
                .select_from(ImportModel)
                .where(
                    ImportModel.repository_id == repository_id,
                    ImportModel.resolution_status.in_(
                        ["unresolved", "ambiguous", "dynamic_unresolved", "unsupported"]
                    ),
                )
            )
            or 0
        )
        external = int(
            session.scalar(
                select(func.count())
                .select_from(ExternalDependency)
                .where(ExternalDependency.repository_id == repository_id)
            )
            or 0
        )
        parsed = int(session.scalar(select(func.count()).select_from(FileModel).where(
            FileModel.repository_id == repository_id, FileModel.parse_status.in_(["success", "partial", "ok"])
        )) or 0)
        failed = int(session.scalar(select(func.count()).select_from(FileModel).where(
            FileModel.repository_id == repository_id, FileModel.parse_status.in_(["failed", "error"])
        )) or 0)
        symbols = int(session.scalar(select(func.count()).select_from(Symbol).join(
            FileModel, FileModel.id == Symbol.file_id
        ).where(FileModel.repository_id == repository_id)) or 0)
        imports = int(session.scalar(select(func.count()).select_from(ImportModel).where(
            ImportModel.repository_id == repository_id
        )) or 0)
        return AnalysisSummary(
            repository_id=repository_id,
            parsed=int(report.get("parsed", parsed)),
            failed=int(report.get("failed", failed)),
            unsupported=int(report.get("unsupported", 0)),
            unresolved=int(report.get("unresolved", unresolved)),
            external=int(report.get("external_declared", external)),
            edges=int(report.get("edges", len(deps))),
            symbols=int(report.get("symbols", symbols)),
            imports=int(report.get("imports", imports)),
            cycles=int(report.get("cycles", len(cycles))),
            files_with_cycles=int(report.get("files_with_cycles", len({m for c in cycles for m in c}))),
            indexed_files=int(report.get("indexed_files", 0)),
            code_files=int(report.get("code_files", 0)),
            eligible_files=int(report.get("eligible_files", 0)),
            partial=int(report.get("partial", 0)),
            skipped=int(report.get("skipped", 0)),
            resolved_local=int(report.get("resolved_local", len(deps))),
            external_declared=int(report.get("external_declared", external)),
            standard_library=int(report.get("standard_library", 0)),
            dynamic=int(report.get("dynamic", 0)),
            parse_errors=int(report.get("parse_errors", 0)),
            languages=dict(report.get("languages", {})),
            limitations=list(report.get("limitations", [])),
        )


def _symbol_out(s: Symbol) -> SymbolOut:
    return SymbolOut(
        id=s.id,
        file_id=s.file_id,
        name=s.name,
        qualified_name=s.qualified_name,
        symbol_type=s.symbol_type,
        start_line=s.start_line,
        end_line=s.end_line,
        parent_symbol_id=s.parent_symbol_id,
        is_exported=s.is_exported,
        visibility=s.visibility,
        decorators=json.loads(s.decorators_json or "[]"),
        export_kind=s.export_kind,
        language=s.language,
        metadata=json.loads(s.metadata_json or "{}"),
    )


def _import_out(i: ImportModel, paths: dict[str, str]) -> ImportOut:
    targets = json.loads(i.target_paths_json or "[]")
    if i.target_file_id and not targets:
        targets = [paths.get(i.target_file_id, "")]
    return ImportOut(
        id=i.id,
        source_file_id=i.source_file_id,
        source_path=paths.get(i.source_file_id, ""),
        raw_specifier=i.raw_specifier,
        imported_names=json.loads(i.imported_names_json or "[]"),
        alias=i.alias,
        import_kind=i.import_kind,
        line=i.line,
        column=i.column,
        evidence_text=i.evidence_text,
        adapter=i.adapter,
        parser_version=i.parser_version,
        is_relative=i.is_relative,
        is_dynamic=i.is_dynamic,
        is_type_only=i.is_type_only,
        module=i.module,
        level=i.level,
        resolution_status=i.resolution_status,
        resolution_reason=i.resolution_reason,
        resolution_method=i.resolution_method,
        declared_in=i.declared_in,
        target_file_id=i.target_file_id,
        target_path=paths.get(i.target_file_id or "") or None,
        target_paths=targets,
        candidates=json.loads(i.candidates_json or "[]"),
        bindings=json.loads(i.bindings_json or "[]"),
        confidence=i.confidence,
    )


def _dependency_out(d: Dependency, paths: dict[str, str]) -> DependencyOut:
    return DependencyOut(
        id=d.id,
        import_id=d.import_id,
        source_file_id=d.source_file_id,
        source_path=paths.get(d.source_file_id, ""),
        target_file_id=d.target_file_id,
        target_path=paths.get(d.target_file_id, ""),
        relationship_type=d.relationship_type,
        confidence=d.confidence,
        line=d.line,
        evidence_text=d.evidence_text,
        adapter=d.adapter,
    )
