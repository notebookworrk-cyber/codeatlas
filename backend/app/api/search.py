"""Global search across files, symbols and imports."""

from __future__ import annotations

from fastapi import APIRouter, Query
from sqlalchemy import or_, select

from app.database.engine import session_scope
from app.models.file import FileModel
from app.models.import_ import ImportModel
from app.models.symbol import Symbol
from app.schemas.search import SearchResponse, SearchResult
from app.services.repository_service import get_repository

router = APIRouter(prefix="/api/repositories", tags=["search"])


@router.get("/{repository_id}/search", response_model=SearchResponse)
def search_endpoint(
    repository_id: str,
    q: str = Query(default="", max_length=200),
    limit: int = Query(100, ge=1, le=500),
) -> SearchResponse:
    get_repository(repository_id)
    query = q.strip()
    if len(query) < 1:
        return SearchResponse(query=query, results=[], truncated=False)

    needle = f"%{query.lower()}%"
    results: list[SearchResult] = []

    with session_scope() as session:
        files = session.scalars(
            select(FileModel)
            .where(
                FileModel.repository_id == repository_id,
                or_(FileModel.relative_path.ilike(needle), FileModel.filename.ilike(needle)),
            )
            .order_by(FileModel.relative_path)
            .limit(limit)
        ).all()
        results.extend(
            SearchResult(
                kind="file",
                title=f.relative_path.replace("\\", "/"),
                subtitle=f"{f.language or 'unknown'} · {f.parse_status}",
                file_id=f.id,
                repository_id=repository_id,
            )
            for f in files
        )

        symbols = session.scalars(
            select(Symbol)
            .join(FileModel, FileModel.id == Symbol.file_id)
            .where(
                FileModel.repository_id == repository_id,
                or_(Symbol.name.ilike(needle), Symbol.qualified_name.ilike(needle)),
            )
            .order_by(Symbol.name)
            .limit(limit)
        ).all()
        path_of = {
            f.id: f.relative_path.replace("\\", "/")
            for f in session.scalars(select(FileModel).where(FileModel.repository_id == repository_id)).all()
        }
        results.extend(
            SearchResult(
                kind="symbol",
                title=s.name,
                subtitle=f"{s.symbol_type} · {path_of.get(s.file_id, '')}:{s.start_line}",
                file_id=s.file_id,
                line=s.start_line,
                repository_id=repository_id,
            )
            for s in symbols
        )

        imports = session.scalars(
            select(ImportModel)
            .where(
                ImportModel.repository_id == repository_id,
                ImportModel.raw_specifier.ilike(needle),
            )
            .order_by(ImportModel.raw_specifier)
            .limit(limit)
        ).all()
        results.extend(
            SearchResult(
                kind="import",
                title=i.raw_specifier,
                subtitle=f"{path_of.get(i.source_file_id, '')}:{i.line} · {i.resolution_status}",
                file_id=i.source_file_id,
                line=i.line,
                repository_id=repository_id,
            )
            for i in imports
        )

    truncated = len(results) >= limit * 3
    return SearchResponse(query=query, results=results[: limit * 3], truncated=truncated)
