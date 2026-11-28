"""Analysis evidence fields, stable identities, canonical statuses.

Revision ID: 0005_analysis_evidence
Revises: 0004_health_metrics
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0005_analysis_evidence"
down_revision = "0004_health_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ---- files: incremental bookkeeping ---------------------------------
    op.add_column("files", sa.Column("analyzed_content_hash", sa.String(), nullable=True))
    op.add_column("files", sa.Column("parser_version", sa.String(), nullable=True))
    op.add_column(
        "files",
        sa.Column("analysis_state", sa.String(), nullable=False, server_default="pending"),
    )
    op.execute("UPDATE files SET parse_status='success' WHERE parse_status='ok'")
    op.execute("UPDATE files SET parse_status='failed' WHERE parse_status='error'")
    op.execute("UPDATE files SET parse_status='skipped' WHERE parse_status='binary'")
    op.execute(
        """
        UPDATE files SET analysis_state = CASE
            WHEN parse_status IN ('success','partial','failed') THEN 'stale'
            WHEN parse_status = 'unsupported' THEN 'unsupported'
            WHEN parse_status = 'skipped' THEN 'skipped'
            ELSE 'pending'
        END
        """
    )

    # ---- symbols: repository scope, metadata, duplicate prevention ------
    op.add_column("symbols", sa.Column("repository_id", sa.String(length=36), nullable=True))
    op.execute(
        "UPDATE symbols SET repository_id = "
        "(SELECT files.repository_id FROM files WHERE files.id = symbols.file_id)"
    )
    # Derived rows without a parent file cannot be trusted; safe to discard.
    op.execute("DELETE FROM symbols WHERE repository_id IS NULL")
    op.add_column("symbols", sa.Column("language", sa.String(), nullable=True))
    op.execute(
        "UPDATE symbols SET language = "
        "(SELECT files.language FROM files WHERE files.id = symbols.file_id)"
    )
    op.add_column(
        "symbols",
        sa.Column("export_kind", sa.String(), nullable=False, server_default="none"),
    )
    op.add_column(
        "symbols",
        sa.Column("metadata_json", sa.String(), nullable=False, server_default="{}"),
    )
    op.execute(
        """
        DELETE FROM symbols WHERE id NOT IN (
            SELECT MIN(id) FROM symbols
            GROUP BY file_id, qualified_name, symbol_type, start_line
        )
        """
    )
    with op.batch_alter_table("symbols") as batch:
        batch.alter_column("repository_id", nullable=False)
        batch.create_unique_constraint(
            "uq_symbols_identity",
            ["file_id", "qualified_name", "symbol_type", "start_line"],
        )
    op.create_index("idx_symbols_repo", "symbols", ["repository_id"])

    # ---- imports: resolution evidence -----------------------------------
    op.add_column("imports", sa.Column("parser_version", sa.String(), nullable=False, server_default="unknown"))
    op.add_column("imports", sa.Column("module", sa.String(), nullable=True))
    op.add_column("imports", sa.Column("level", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("imports", sa.Column("bindings_json", sa.String(), nullable=False, server_default="[]"))
    op.add_column("imports", sa.Column("resolution_method", sa.String(), nullable=False, server_default="none"))
    op.add_column("imports", sa.Column("declared_in", sa.String(), nullable=True))
    op.add_column("imports", sa.Column("target_paths_json", sa.String(), nullable=False, server_default="[]"))
    op.execute("UPDATE imports SET resolution_status='standard_library' WHERE resolution_status='builtin'")
    op.execute(
        "UPDATE imports SET resolution_status='unresolved', "
        "resolution_reason=COALESCE(resolution_reason,'') || ' [legacy unlabeled external classification]' "
        "WHERE resolution_status='external'"
    )

    # ---- dependencies: one edge per resolved import target --------------
    with op.batch_alter_table("dependencies") as batch:
        batch.drop_constraint("uq_dependencies_import", type_="unique")
        batch.create_unique_constraint(
            "uq_dependencies_import_target", ["import_id", "target_file_id"]
        )

    # ---- external dependencies: manifest evidence -----------------------
    op.add_column(
        "external_dependencies",
        sa.Column("declared", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("external_dependencies", sa.Column("declared_in", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("external_dependencies", "declared_in")
    op.drop_column("external_dependencies", "declared")
    with op.batch_alter_table("dependencies") as batch:
        batch.drop_constraint("uq_dependencies_import_target", type_="unique")
        batch.create_unique_constraint("uq_dependencies_import", ["import_id"])
    for name in ("target_paths_json", "declared_in", "resolution_method", "bindings_json", "level", "module", "parser_version"):
        op.drop_column("imports", name)
    op.drop_index("idx_symbols_repo", table_name="symbols")
    with op.batch_alter_table("symbols") as batch:
        batch.drop_constraint("uq_symbols_identity", type_="unique")
    op.drop_column("symbols", "metadata_json")
    op.drop_column("symbols", "export_kind")
    op.drop_column("symbols", "language")
    op.drop_column("symbols", "repository_id")
    op.drop_column("files", "analysis_state")
    op.drop_column("files", "parser_version")
    op.drop_column("files", "analyzed_content_hash")
