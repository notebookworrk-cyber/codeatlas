"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.analysis.scan_service import recover_interrupted_runs
from app.api.analysis import router as analysis_router
from app.api.architecture import router as architecture_router
from app.api.documentation import router as documentation_router
from app.api.git import router as git_router
from app.api.health import router as code_health_router
from app.api.impact import router as impact_router
from app.api.repositories import router as repositories_router
from app.api.search import router as search_router
from app.api.system import router as system_router
from app.config import APP_NAME, APP_VERSION, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, get_logger
from app.core.security import (
    HostCheckMiddleware,
    OriginCheckMiddleware,
    SecurityHeadersMiddleware,
)
from app.database.migrate import apply_migrations

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("Starting %s %s", settings.app_name, settings.version)
    logger.info("Data directory: %s", settings.resolved_data_dir)
    apply_migrations()
    recovered = recover_interrupted_runs()
    if recovered:
        logger.info("Recovered %d interrupted analysis runs", recovered)
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # Order matters: security/headers wrap CORS.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        OriginCheckMiddleware,
        allowed_origins=settings.cors_origins,
        allowed_hosts=settings.allowed_hosts,
    )
    app.add_middleware(HostCheckMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)
    app.include_router(system_router)
    app.include_router(repositories_router)
    app.include_router(analysis_router)
    app.include_router(architecture_router)
    app.include_router(impact_router)
    app.include_router(git_router)
    app.include_router(code_health_router)
    app.include_router(documentation_router)
    app.include_router(search_router)

    return app


app = create_app()
