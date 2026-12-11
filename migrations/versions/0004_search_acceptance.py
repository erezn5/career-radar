"""Separate discovery time and index default search visibility."""

import sqlalchemy as sa
from alembic import op

revision = "0004_search_acceptance"
down_revision = "0003_intelligence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("intelligence_documents", sa.Column("discovered_at", sa.DateTime(timezone=True)))
    op.add_column(
        "intelligence_documents",
        sa.Column("has_open_members", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.execute("""
        UPDATE intelligence_documents AS document
        SET discovered_at = COALESCE(
            (SELECT min(job.first_seen_at)
             FROM canonical_memberships AS membership JOIN jobs AS job ON job.id = membership.job_id
             WHERE membership.canonical_id = document.canonical_id AND membership.ended_at IS NULL),
            (SELECT job.first_seen_at FROM jobs AS job WHERE job.id = document.representative_job_id)
        )
    """)
    op.alter_column("intelligence_documents", "discovered_at", nullable=False)
    op.create_index(
        "ix_intelligence_discovery",
        "intelligence_documents",
        ["has_open_members", "discovered_at", "canonical_id"],
    )
    op.create_index(
        "ix_intelligence_categories",
        "intelligence_documents",
        ["categories"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.execute("DELETE FROM intelligence_documents WHERE NOT has_open_members")
    op.drop_index("ix_intelligence_categories", table_name="intelligence_documents")
    op.drop_index("ix_intelligence_discovery", table_name="intelligence_documents")
    op.drop_column("intelligence_documents", "has_open_members")
    op.drop_column("intelligence_documents", "discovered_at")
