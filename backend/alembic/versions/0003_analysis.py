"""Symbols, imports, dependencies, external dependencies.

Revision ID: 0003_analysis
Revises: 0002_repositories_files_runs
Create Date: 2026-11-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0003_analysis"
down_revision = "0002_repositories_files_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "symbols",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("file_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("qualified_name", sa.String(), nullable=False),
        sa.Column("symbol_type", sa.String(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("parent_symbol_id", sa.String(length=36), nullable=True),
        sa.Column("is_exported", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("visibility", sa.String(), nullable=True),
        sa.Column("decorators_json", sa.String(), nullable=False, server_default="[]"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_symbol_id"], ["symbols.id"], ondelete="SET NULL"),
    )
    op.create_index("idx_symbols_file", "symbols", ["file_id"])
    op.create_index("idx_symbols_name", "symbols", ["name"])

    op.create_table(
        "imports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repository_id", sa.String(length=36), nullable=False),
        sa.Column("source_file_id", sa.String(length=36), nullable=False),
        sa.Column("raw_specifier", sa.String(), nullable=False),
        sa.Column("imported_names_json", sa.String(), nullable=False, server_default="[]"),
        sa.Column("alias", sa.String(), nullable=True),
        sa.Column("import_kind", sa.String(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("column", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("evidence_text", sa.String(), nullable=False, server_default=""),
        sa.Column("adapter", sa.String(), nullable=False),
        sa.Column("is_relative", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_dynamic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_type_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("resolution_status", sa.String(), nullable=False, server_default="unresolved"),
        sa.Column("resolution_reason", sa.String(), nullable=True),
        sa.Column("target_file_id", sa.String(length=36), nullable=True),
        sa.Column("candidates_json", sa.String(), nullable=False, server_default="[]"),
        sa.Column("confidence", sa.String(), nullable=False, server_default="unresolved"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_file_id"], ["files.id"], ondelete="SET NULL"),
    )
    op.create_index("idx_imports_repo", "imports", ["repository_id"])
    op.create_index("idx_imports_source", "imports", ["source_file_id"])
    op.create_index("idx_imports_target", "imports", ["target_file_id"])
    op.create_index("idx_imports_status", "imports", ["repository_id", "resolution_status"])

    op.create_table(
        "dependencies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repository_id", sa.String(length=36), nullable=False),
        sa.Column("source_file_id", sa.String(length=36), nullable=False),
        sa.Column("target_file_id", sa.String(length=36), nullable=False),
        sa.Column("import_id", sa.String(length=36), nullable=False),
        sa.Column("relationship_type", sa.String(), nullable=False, server_default="imports"),
        sa.Column("confidence", sa.String(), nullable=False, server_default="confirmed"),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("evidence_text", sa.String(), nullable=False, server_default=""),
        sa.Column("adapter", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["import_id"], ["imports.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("import_id", name="uq_dependencies_import"),
    )
    op.create_index("idx_deps_repo", "dependencies", ["repository_id"])
    op.create_index("idx_deps_source", "dependencies", ["source_file_id"])
    op.create_index("idx_deps_target", "dependencies", ["target_file_id"])

    op.create_table(
        "external_dependencies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repository_id", sa.String(length=36), nullable=False),
        sa.Column("source_file_id", sa.String(length=36), nullable=False),
        sa.Column("import_id", sa.String(length=36), nullable=False),
        sa.Column("package_name", sa.String(), nullable=False),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("relationship_type", sa.String(), nullable=False, server_default="imports"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["import_id"], ["imports.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_ext_repo", "external_dependencies", ["repository_id"])
    op.create_index("idx_ext_source", "external_dependencies", ["source_file_id"])


def downgrade() -> None:
    op.drop_table("external_dependencies")
    op.drop_table("dependencies")
    op.drop_table("imports")
    op.drop_table("symbols")
