"""Persisted structural cycle group for an analysis run."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class DependencyCycle(Base):
    __tablename__ = "dependency_cycles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    cycle_key: Mapped[str] = mapped_column(String, nullable=False)
    members_json: Mapped[str] = mapped_column(String, nullable=False)
    member_file_ids_json: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    internal_edges_json: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    edge_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detection_status: Mapped[str] = mapped_column(String, nullable=False, default="structural")
    created_at: Mapped[str] = mapped_column(String, nullable=False)
