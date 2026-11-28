"""Repositories, files, analysis runs.

Revision ID: 0002_repositories_files_runs
Revises: 0001_initial
Create Date: 2026-11-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_repositories_files_runs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repositories",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("root_path", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("last_indexed_at", sa.String(), nullable=True),
        sa.Column("fingerprint", sa.String(), nullable=True),
        sa.Column("index_state", sa.String(), nullable=False, server_default="none"),
        sa.Column("settings_json", sa.String(), nullable=False, server_default="{}"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("root_path", name="uq_repositories_root_path"),
    )

    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repository_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(), nullable=False, server_default="scan"),
        sa.Column("mode", sa.String(), nullable=False, server_default="full"),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("started_at", sa.String(), nullable=False),
        sa.Column("completed_at", sa.String(), nullable=True),
        sa.Column("progress_json", sa.String(), nullable=False, server_default="{}"),
        sa.Column("stats_json", sa.String(), nullable=False, server_default="{}"),
        sa.Column("error", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_runs_repo", "analysis_runs", ["repository_id", "started_at"])

    op.create_table(
        "files",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repository_id", sa.String(length=36), nullable=False),
        sa.Column("relative_path", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("extension", sa.String(), nullable=True),
        sa.Column("language", sa.String(), nullable=True),
        sa.Column("size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content_hash", sa.String(), nullable=True),
        sa.Column("parse_status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("is_binary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_source", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_seen_run_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("repository_id", "relative_path", name="uq_files_repo_path"),
    )
    op.create_index("idx_files_repo", "files", ["repository_id"])
    op.create_index("idx_files_repo_path", "files", ["repository_id", "relative_path"])
    op.create_index("idx_files_language", "files", ["repository_id", "language"])


def downgrade() -> None:
    op.drop_table("files")
    op.drop_index("idx_runs_repo", table_name="analysis_runs")
    op.drop_table("analysis_runs")
    op.drop_table("repositories")
