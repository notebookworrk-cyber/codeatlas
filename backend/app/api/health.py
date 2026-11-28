"""Code health API."""

from __future__ import annotations

from fastapi import APIRouter

from app.analysis.health_service import build_health_report
from app.database.engine import session_scope
from app.schemas.health import HealthReport
from app.services.repository_service import get_repository

router = APIRouter(prefix="/api/repositories", tags=["code-health"])


@router.get("/{repository_id}/code-health", response_model=HealthReport)
def code_health_endpoint(repository_id: str) -> HealthReport:
    get_repository(repository_id)
    with session_scope() as session:
        return build_health_report(session, repository_id)
