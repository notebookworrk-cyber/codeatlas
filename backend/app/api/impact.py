"""Change impact analysis API."""

from __future__ import annotations

from fastapi import APIRouter

from app.analysis.impact_service import analyze_impact
from app.database.engine import session_scope
from app.schemas.impact import ImpactReport, ImpactRequest
from app.services.repository_service import get_repository

router = APIRouter(prefix="/api/repositories", tags=["impact"])


@router.post("/{repository_id}/impact", response_model=ImpactReport)
def impact_endpoint(repository_id: str, payload: ImpactRequest) -> ImpactReport:
    get_repository(repository_id)
    with session_scope() as session:
        return analyze_impact(
            session,
            repository_id,
            payload.file_ids,
            depth=payload.depth,
            include_unresolved=payload.include_unresolved,
        )
