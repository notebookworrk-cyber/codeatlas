"""Documentation generation and export API."""

from __future__ import annotations

from fastapi import APIRouter, Query, Response

from app.database.engine import session_scope
from app.documentation.graph_svg import graph_to_svg
from app.documentation.render import to_html, to_json, to_markdown
from app.documentation.service import build_document
from app.graph.builder import build_architecture_graph
from app.schemas.documentation import Documentation
from app.services.repository_service import get_repository

router = APIRouter(prefix="/api/repositories", tags=["documentation"])


@router.post("/{repository_id}/documentation/generate", response_model=Documentation)
def generate_endpoint(repository_id: str) -> Documentation:
    get_repository(repository_id)
    with session_scope() as session:
        return build_document(session, repository_id)


@router.get("/{repository_id}/documentation/export")
def export_endpoint(
    repository_id: str,
    format: str = Query("md", pattern="^(md|html|json)$"),
) -> Response:
    get_repository(repository_id)
    with session_scope() as session:
        doc = build_document(session, repository_id)
    if format == "json":
        return Response(to_json(doc), media_type="application/json")
    if format == "html":
        return Response(to_html(doc), media_type="text/html; charset=utf-8")
    return Response(to_markdown(doc), media_type="text/markdown; charset=utf-8")


@router.get("/{repository_id}/documentation/graph.svg")
def graph_export_endpoint(
    repository_id: str,
    granularity: str = Query("file", pattern="^(file|directory)$"),
    include_external: bool = False,
    limit: int = Query(200, ge=1, le=500),
) -> Response:
    get_repository(repository_id)
    with session_scope() as session:
        graph = build_architecture_graph(
            session,
            repository_id,
            granularity=granularity,
            include_external=include_external,
            limit=limit,
        )
    return Response(graph_to_svg(graph), media_type="image/svg+xml")
