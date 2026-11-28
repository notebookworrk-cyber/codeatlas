"""Per-run analysis reports, structured errors and persisted cycle groups.

Revision ID: 0006_analysis_reports
Revises: 0005_analysis_evidence
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0006_analysis_reports"
down_revision = "0005_analysis_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "analysis_runs",
        sa.Column("report_json", sa.String(), nullable=False, server_default="{}"),
    )
    op.add_column("analysis_runs", sa.Column("stage", sa.String(), nullable=True))

    op.create_table(
        "analysis_errors",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repository_id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("file_id", sa.String(length=36), nullable=True),
        sa.Column("stage", sa.String(), nullable=False, server_default="parsing"),
        sa.Column("severity", sa.String(), nullable=False, server_default="error"),
        sa.Column("error_type", sa.String(), nullable=False, server_default="parse_error"),
        sa.Column("message", sa.String(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("column", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["analysis_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="SET NULL"),
    )
    op.create_index("idx_analysis_errors_repo", "analysis_errors", ["repository_id"])
    op.create_index("idx_analysis_errors_run", "analysis_errors", ["run_id"])

    op.create_table(
        "dependency_cycles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("repository_id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("cycle_key", sa.String(), nullable=False),
        sa.Column("members_json", sa.String(), nullable=False),
        sa.Column("member_file_ids_json", sa.String(), nullable=False, server_default="[]"),
        sa.Column("internal_edges_json", sa.String(), nullable=False, server_default="[]"),
        sa.Column("edge_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("detection_status", sa.String(), nullable=False, server_default="structural"),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["analysis_runs.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_cycles_repo", "dependency_cycles", ["repository_id"])
    op.create_index("idx_cycles_run", "dependency_cycles", ["run_id"])


def downgrade() -> None:
    op.drop_index("idx_cycles_run", table_name="dependency_cycles")
    op.drop_index("idx_cycles_repo", table_name="dependency_cycles")
    op.drop_table("dependency_cycles")
    op.drop_index("idx_analysis_errors_run", table_name="analysis_errors")
    op.drop_index("idx_analysis_errors_repo", table_name="analysis_errors")
    op.drop_table("analysis_errors")
    op.drop_column("analysis_runs", "stage")
    op.drop_column("analysis_runs", "report_json")
