"""Architecture graph API."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.database.engine import session_scope
from app.graph.builder import build_architecture_graph
from app.schemas.architecture import ArchitectureGraph
from app.services.repository_service import get_repository

router = APIRouter(prefix="/api/repositories", tags=["architecture"])


@router.get("/{repository_id}/architecture", response_model=ArchitectureGraph)
def architecture_endpoint(
    repository_id: str,
    granularity: str = Query("directory", pattern="^(file|directory)$"),
    focus: str | None = None,
    depth: int = Query(1, ge=0, le=8),
    direction: str = Query("both", pattern="^(both|incoming|outgoing)$"),
    include_external: bool = False,
    language: str | None = None,
    directory: str | None = None,
    limit: int = Query(300, ge=1, le=500),
) -> ArchitectureGraph:
    get_repository(repository_id)
    with session_scope() as session:
        return build_architecture_graph(
            session,
            repository_id,
            granularity=granularity,
            focus=focus,
            depth=depth,
            direction=direction,
            include_external=include_external,
            language=language,
            directory=directory,
            limit=limit,
        )
