"""Import evidence ORM model."""

from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ImportModel(Base):
    __tablename__ = "imports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    source_file_id: Mapped[str] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_specifier: Mapped[str] = mapped_column(String, nullable=False)
    imported_names_json: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    alias: Mapped[str | None] = mapped_column(String, nullable=True)
    import_kind: Mapped[str] = mapped_column(String, nullable=False)
    line: Mapped[int] = mapped_column(Integer, nullable=False)
    column: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evidence_text: Mapped[str] = mapped_column(String, nullable=False, default="")
    adapter: Mapped[str] = mapped_column(String, nullable=False)
    parser_version: Mapped[str] = mapped_column(String, nullable=False, default="unknown")
    is_relative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_dynamic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_type_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    module: Mapped[str | None] = mapped_column(String, nullable=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resolution_status: Mapped[str] = mapped_column(String, nullable=False, default="unresolved")
    resolution_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    resolution_method: Mapped[str] = mapped_column(String, nullable=False, default="none")
    declared_in: Mapped[str | None] = mapped_column(String, nullable=True)
    target_file_id: Mapped[str | None] = mapped_column(ForeignKey("files.id", ondelete="SET NULL"), nullable=True)
    target_paths_json: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    candidates_json: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    bindings_json: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    confidence: Mapped[str] = mapped_column(String, nullable=False, default="unresolved")
