"""Scan job schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ScanStartRequest(BaseModel):
    mode: str = Field(default="full", pattern="^(full|incremental)$")
    exclusions: list[str] | None = None


class ScanStatus(BaseModel):
    run_id: str | None
    repository_id: str
    status: str  # none|queued|running|completed|cancelled|failed|interrupted
    mode: str | None = None
    phase: str | None = None
    progress: dict[str, Any] = Field(default_factory=dict)
    stats: dict[str, Any] = Field(default_factory=dict)
    started_at: str | None = None
    completed_at: str | None = None
    error: str | None = None


class ScanRunAccepted(BaseModel):
    run_id: str
    repository_id: str
    status: str
