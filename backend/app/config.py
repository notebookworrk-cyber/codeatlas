"""Typed application settings.

All settings can be provided via ``CODEATLAS_*`` environment variables or a
``.env`` file. No secrets are read from the analyzed repository; source code
and repository data are never sent anywhere.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "CODEATLAS"
APP_VERSION = "0.1.0"

DEFAULT_EXCLUDED_DIRS: tuple[str, ...] = (
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "coverage",
    ".next",
    "target",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
)


def _default_data_dir() -> Path:
    explicit = os.environ.get("CODEATLAS_DATA_DIR")
    if explicit:
        return Path(explicit).expanduser()
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / ".local" / "share"
    return base / "CODEATLAS"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CODEATLAS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = APP_NAME
    version: str = APP_VERSION

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"

    # Data
    data_dir: Path = Field(default_factory=_default_data_dir)
    database_url: str | None = None

    # CORS / security (loopback only by default)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    allowed_hosts: list[str] = ["127.0.0.1", "localhost", "testserver"]
    serve_frontend: bool = True
    frontend_dist: Path | None = None

    # Scanning defaults (used by later milestones)
    default_exclusions: list[str] = list(DEFAULT_EXCLUDED_DIRS)
    max_file_size_bytes: int = 2 * 1024 * 1024

    @property
    def resolved_data_dir(self) -> Path:
        return self.data_dir.expanduser().resolve()

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        db_path = self.resolved_data_dir / "codeatlas.db"
        return f"sqlite+pysqlite:///{db_path.as_posix()}"

    @property
    def resolved_frontend_dist(self) -> Path | None:
        if self.frontend_dist is not None:
            return self.frontend_dist.expanduser().resolve()
        candidate = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
        return candidate if candidate.exists() else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
