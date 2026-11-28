"""Apply Alembic migrations programmatically on startup."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.config import get_settings

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
ALEMBIC_DIR = BACKEND_ROOT / "alembic"
ALEMBIC_INI = BACKEND_ROOT / "alembic.ini"


def apply_migrations() -> None:
    settings = get_settings()
    settings.resolved_data_dir.mkdir(parents=True, exist_ok=True)

    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_DIR))
    cfg.set_main_option("sqlalchemy.url", settings.resolved_database_url)
    command.upgrade(cfg, "head")
