"""Pytest fixtures. Uses a temporary data directory; never touches a real repo."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from app.config import get_settings
from app.database.engine import get_engine, get_session_factory
from fastapi.testclient import TestClient


@pytest.fixture
def app(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("CODEATLAS_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()

    from app.main import create_app

    return create_app()


@pytest.fixture
def client(app) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    with TestClient(app) as test_client:
        yield test_client
