"""System health and information endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from app.config import APP_NAME, APP_VERSION, get_settings
from app.database.engine import session_scope

router = APIRouter(prefix="/api", tags=["system"])


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str


class SystemInfo(BaseModel):
    app_name: str
    version: str
    data_dir: str
    database_url_scheme: str
    docs_url: str
    source_local_only: bool


def _database_ok() -> bool:
    try:
        with session_scope() as session:
            session.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 - health check must not raise
        return False


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        database="ok" if _database_ok() else "error",
    )


@router.get("/system/info", response_model=SystemInfo)
def system_info() -> SystemInfo:
    settings = get_settings()
    scheme = settings.resolved_database_url.split("://", 1)[0]
    return SystemInfo(
        app_name=APP_NAME,
        version=APP_VERSION,
        data_dir=str(settings.resolved_data_dir),
        database_url_scheme=scheme,
        docs_url="/docs",
        source_local_only=True,
    )
