"""Resolved local dependency edge."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Dependency(Base):
    __tablename__ = "dependencies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    source_file_id: Mapped[str] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True)
    target_file_id: Mapped[str] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True)
    import_id: Mapped[str] = mapped_column(ForeignKey("imports.id", ondelete="CASCADE"), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String, nullable=False, default="imports")
    confidence: Mapped[str] = mapped_column(String, nullable=False, default="confirmed")
    line: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_text: Mapped[str] = mapped_column(String, nullable=False, default="")
    adapter: Mapped[str] = mapped_column(String, nullable=False)

    __table_args__ = (
        UniqueConstraint("import_id", "target_file_id", name="uq_dependencies_import_target"),
    )
