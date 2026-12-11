"""Index normalized titles for bounded PostgreSQL fuzzy retrieval."""

from alembic import op

revision = "0005_title_trigram"
down_revision = "0004_search_acceptance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Shared database extension. Ephemeral test schemas use the same public copy.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")
    op.create_index(
        "ix_intelligence_title_trgm",
        "intelligence_documents",
        ["title_tokens"],
        postgresql_using="gin",
        postgresql_ops={"title_tokens": "public.gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_intelligence_title_trgm", table_name="intelligence_documents")
