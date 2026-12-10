"""Record approved recovery from anomalous snapshots."""

import sqlalchemy as sa
from alembic import op

revision = "0002_recovery"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("collection_runs", sa.Column("applied_revision", sa.BigInteger(), nullable=True))
    op.add_column("collection_runs", sa.Column("snapshot_digest", sa.String(64), nullable=True))
    op.create_unique_constraint(
        "uq_run_source_revision", "collection_runs", ["source_id", "applied_revision"]
    )
    op.create_table(
        "recovery_approvals",
        sa.Column(
            "reviewed_run_id", sa.Uuid(), sa.ForeignKey("collection_runs.id"), primary_key=True
        ),
        sa.Column("operator", sa.String(100), nullable=False),
        sa.Column("review_reference", sa.String(250), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("applied_run_id", sa.Uuid(), sa.ForeignKey("collection_runs.id"), unique=True),
    )


def downgrade() -> None:
    op.drop_table("recovery_approvals")
    op.drop_constraint("uq_run_source_revision", "collection_runs", type_="unique")
    op.drop_column("collection_runs", "snapshot_digest")
    op.drop_column("collection_runs", "applied_revision")
