"""Dependency, symbol, import, cycle, and analysis summary API."""

from __future__ import annotations

import json

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.engine import session_scope
from app.graph.cycles import find_cycles
from app.models.dependency import Dependency
from app.models.external_dependency import ExternalDependency
from app.models.file import FileModel
from app.models.import_ import ImportModel
from app.models.symbol import Symbol
from app.schemas.analysis import (
    AnalysisSummary,
    CycleGroup,
    DependencyOut,
    ExternalDependencyOut,
    ImportOut,
    SymbolOut,
)
from app.services.repository_service import get_repository

router = APIRouter(prefix="/api/repositories", tags=["analysis"])


def _path_map(session: Session, repository_id: str) -> dict[str, str]:
    rows = session.scalars(select(FileModel).where(FileModel.repository_id == repository_id)).all()
    return {f.id: f.relative_path.replace("\\", "/") for f in rows}


@router.get("/{repository_id}/symbols", response_model=list[SymbolOut])
def symbols_endpoint(repository_id: str, file_id: str | None = None) -> list[SymbolOut]:
    get_repository(repository_id)
    with session_scope() as session:
        stmt = select(Symbol).join(FileModel, FileModel.id == Symbol.file_id).where(FileModel.repository_id == repository_id)
        if file_id:
            stmt = stmt.where(Symbol.file_id == file_id)
        rows = session.scalars(stmt.order_by(FileModel.relative_path, Symbol.start_line)).all()
        return [_symbol_out(s) for s in rows]


@router.get("/{repository_id}/imports", response_model=list[ImportOut])
def imports_endpoint(
    repository_id: str,
    file_id: str | None = None,
    resolution_status: str | None = None,
    limit: int = Query(500, ge=1, le=5000),
) -> list[ImportOut]:
    get_repository(repository_id)
    with session_scope() as session:
        paths = _path_map(session, repository_id)
        stmt = select(ImportModel).where(ImportModel.repository_id == repository_id)
        if file_id:
            stmt = stmt.where(ImportModel.source_file_id == file_id)
        if resolution_status:
            stmt = stmt.where(ImportModel.resolution_status == resolution_status)
        rows = session.scalars(stmt.order_by(ImportModel.source_file_id, ImportModel.line).limit(limit)).all()
        return [_import_out(i, paths) for i in rows]


@router.get("/{repository_id}/dependencies", response_model=list[DependencyOut])
def dependencies_endpoint(
    repository_id: str,
    file_id: str | None = None,
    direction: str = Query("outgoing", pattern="^(outgoing|incoming|both)$"),
    limit: int = Query(1000, ge=1, le=10000),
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
        rows = session.scalars(stmt.order_by(Dependency.source_file_id, Dependency.line).limit(limit)).all()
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
            )
            for e in rows
        ]


@router.get("/{repository_id}/cycles", response_model=list[CycleGroup])
def cycles_endpoint(repository_id: str) -> list[CycleGroup]:
    get_repository(repository_id)
    with session_scope() as session:
        paths = _path_map(session, repository_id)
        deps = session.scalars(select(Dependency).where(Dependency.repository_id == repository_id)).all()
        edges = [(paths.get(d.source_file_id, d.source_file_id), paths.get(d.target_file_id, d.target_file_id)) for d in deps]
        return [CycleGroup(members=m, size=len(m)) for m in find_cycles(edges)]


@router.get("/{repository_id}/analysis-summary", response_model=AnalysisSummary)
def summary_endpoint(repository_id: str) -> AnalysisSummary:
    get_repository(repository_id)
    with session_scope() as session:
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
                    ImportModel.resolution_status.in_(["unresolved", "ambiguous"]),
                )
            )
            or 0
        )
        parsed = int(session.scalar(select(func.count()).select_from(FileModel).where(FileModel.repository_id == repository_id, FileModel.parse_status.in_(["ok", "partial"]))) or 0)
        failed = int(session.scalar(select(func.count()).select_from(FileModel).where(FileModel.repository_id == repository_id, FileModel.parse_status == "error")) or 0)
        symbols = int(session.scalar(select(func.count()).select_from(Symbol).join(FileModel, FileModel.id == Symbol.file_id).where(FileModel.repository_id == repository_id)) or 0)
        imports = int(session.scalar(select(func.count()).select_from(ImportModel).where(ImportModel.repository_id == repository_id)) or 0)
        external = int(session.scalar(select(func.count()).select_from(ExternalDependency).where(ExternalDependency.repository_id == repository_id)) or 0)
        files_with_cycles = len({m for c in cycles for m in c})
        return AnalysisSummary(
            repository_id=repository_id,
            parsed=parsed,
            failed=failed,
            unsupported=0,
            unresolved=unresolved,
            external=external,
            edges=len(deps),
            symbols=symbols,
            imports=imports,
            cycles=len(cycles),
            files_with_cycles=files_with_cycles,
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
    )


def _import_out(i: ImportModel, paths: dict[str, str]) -> ImportOut:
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
        is_relative=i.is_relative,
        is_dynamic=i.is_dynamic,
        is_type_only=i.is_type_only,
        resolution_status=i.resolution_status,
        resolution_reason=i.resolution_reason,
        target_file_id=i.target_file_id,
        target_path=paths.get(i.target_file_id or "") or None,
        candidates=json.loads(i.candidates_json or "[]"),
        confidence=i.confidence,
    )


def _dependency_out(d: Dependency, paths: dict[str, str]) -> DependencyOut:
    return DependencyOut(
        id=d.id,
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
