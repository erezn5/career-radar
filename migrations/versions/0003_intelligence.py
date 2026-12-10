"""Add synthetic job intelligence projection"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_intelligence"
down_revision: str | Sequence[str] | None = "0002_recovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "intelligence_state",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("generation", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "canonical_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("anchor_job_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("merged_into_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("id <> merged_into_id", name="ck_canonical_no_self_alias"),
        sa.ForeignKeyConstraint(
            ["anchor_job_id"],
            ["jobs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
        ),
        sa.ForeignKeyConstraint(
            ["merged_into_id"],
            ["canonical_jobs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("anchor_job_id"),
    )
    op.create_table(
        "fixture_identities",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("namespace", sa.String(length=100), nullable=True),
        sa.Column("requisition", sa.String(length=160), nullable=True),
        sa.Column(
            "verified_apply_url", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.CheckConstraint(
            "(namespace IS NULL) = (requisition IS NULL)", name="ck_fixture_requisition_pair"
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
        ),
        sa.PrimaryKeyConstraint("job_id"),
    )
    op.create_table(
        "canonical_memberships",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("canonical_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("evidence_reference", sa.Text(), nullable=False),
        sa.Column("rule_version", sa.String(length=16), nullable=False),
        sa.CheckConstraint("ended_at >= started_at", name="ck_membership_period"),
        sa.ForeignKeyConstraint(
            ["canonical_id"],
            ["canonical_jobs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_canonical_memberships_canonical_id"),
        "canonical_memberships",
        ["canonical_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_canonical_memberships_job_id"), "canonical_memberships", ["job_id"], unique=False
    )
    op.create_index(
        "uq_membership_current_job",
        "canonical_memberships",
        ["job_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_table(
        "intelligence_documents",
        sa.Column("canonical_id", sa.Uuid(), nullable=False),
        sa.Column("representative_job_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("title_tokens", sa.Text(), nullable=False),
        sa.Column("aliases", sa.Text(), nullable=False),
        sa.Column("facets", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("locations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("locality_ids", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=True),
        sa.Column("eligible_remote_country", sa.String(length=2), nullable=True),
        sa.Column("arrangement", sa.String(length=16), nullable=True),
        sa.Column("seniority", sa.String(length=16), nullable=True),
        sa.Column("management_track", sa.Boolean(), nullable=True),
        sa.Column("categories", postgresql.ARRAY(sa.String(length=24)), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("posting_url", sa.Text(), nullable=False),
        sa.Column("sort_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "simple_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('simple'::regconfig, title_tokens), 'A') || setweight(to_tsvector('simple'::regconfig, aliases), 'B') || setweight(to_tsvector('simple'::regconfig, facets), 'C') || setweight(to_tsvector('simple'::regconfig, body), 'D')",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "english_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('english'::regconfig, title_tokens), 'A') || setweight(to_tsvector('english'::regconfig, aliases), 'B') || setweight(to_tsvector('english'::regconfig, facets), 'C') || setweight(to_tsvector('english'::regconfig, body), 'D')",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["canonical_id"],
            ["canonical_jobs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["representative_job_id"],
            ["jobs.id"],
        ),
        sa.PrimaryKeyConstraint("canonical_id"),
    )
    op.create_index(
        "ix_intelligence_english",
        "intelligence_documents",
        ["english_vector"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_intelligence_localities",
        "intelligence_documents",
        ["locality_ids"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_intelligence_simple",
        "intelligence_documents",
        ["simple_vector"],
        unique=False,
        postgresql_using="gin",
    )
    op.add_column(
        "career_sources",
        sa.Column("synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_check_constraint(
        "ck_synthetic_source_disabled", "career_sources", "NOT synthetic OR NOT enabled"
    )


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM career_sources WHERE synthetic) THEN
                RAISE EXCEPTION 'Use a clean database when downgrading a synthetic fixture schema';
            END IF;
        END
        $$;
    """)
    op.drop_constraint("ck_synthetic_source_disabled", "career_sources", type_="check")
    op.drop_column("career_sources", "synthetic")
    op.drop_index(
        "ix_intelligence_simple", table_name="intelligence_documents", postgresql_using="gin"
    )
    op.drop_index(
        "ix_intelligence_localities", table_name="intelligence_documents", postgresql_using="gin"
    )
    op.drop_index(
        "ix_intelligence_english", table_name="intelligence_documents", postgresql_using="gin"
    )
    op.drop_table("intelligence_documents")
    op.drop_index(
        "uq_membership_current_job",
        table_name="canonical_memberships",
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.drop_index(op.f("ix_canonical_memberships_job_id"), table_name="canonical_memberships")
    op.drop_index(op.f("ix_canonical_memberships_canonical_id"), table_name="canonical_memberships")
    op.drop_table("canonical_memberships")
    op.drop_table("fixture_identities")
    op.drop_table("canonical_jobs")
    op.drop_table("intelligence_state")
