"""Add personal saved jobs, applications and preferences."""

from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0007_workspace"
down_revision = "0006_auth"
branch_labels = None
depends_on = None


def owner() -> sa.Column[UUID]:
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


def upgrade() -> None:
    op.alter_column(
        "sign_in_attempts", "destination", existing_type=sa.String(20), type_=sa.String(80)
    )
    op.create_table(
        "saved_jobs",
        owner(),
        sa.Column("posting_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "saved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_saved_jobs_owner_date", "saved_jobs", ["user_id", "saved_at", "posting_id"])
    op.create_table(
        "tracked_applications",
        owner(),
        sa.Column("posting_id", sa.Uuid(), primary_key=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("applied_on", sa.Date(), nullable=False),
        sa.Column("notes", sa.String(2000)),
        sa.CheckConstraint(
            "status IN ('applied', 'interview', 'offer', 'rejected', 'withdrawn')",
            name="ck_tracked_application_status",
        ),
    )
    op.create_index(
        "ix_tracked_applications_owner_date",
        "tracked_applications",
        ["user_id", "applied_on", "posting_id"],
    )
    op.create_table(
        "candidate_preferences",
        owner(),
        sa.Column("titles", ARRAY(sa.String(100)), nullable=False),
        sa.Column("categories", ARRAY(sa.String(16)), nullable=False),
        sa.Column("seniority", ARRAY(sa.String(16)), nullable=False),
        sa.Column("locality_ids", ARRAY(sa.Integer), nullable=False),
        sa.Column("arrangements", ARRAY(sa.String(16)), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("candidate_preferences")
    op.drop_table("tracked_applications")
    op.drop_table("saved_jobs")
    # These transient attempts are understood only by the newer callback.
    op.execute(
        "DELETE FROM sign_in_attempts WHERE destination NOT IN ('/en/profile', '/he/profile', '/en/admin', '/he/admin')"
    )
    op.alter_column(
        "sign_in_attempts", "destination", existing_type=sa.String(80), type_=sa.String(20)
    )
