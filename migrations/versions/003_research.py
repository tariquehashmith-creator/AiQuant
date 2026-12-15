"""Store immutable report revisions, operator reviews and model attempts."""
from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""
    CREATE TABLE reports (
        id uuid PRIMARY KEY, instrument text NOT NULL, source text NOT NULL REFERENCES snapshots,
        available_at timestamptz NOT NULL, ingested_at timestamptz DEFAULT clock_timestamp() NOT NULL,
        rights text NOT NULL, external_ok boolean NOT NULL, synthetic boolean NOT NULL,
        extraction jsonb NOT NULL, reviewed_at timestamptz,
        UNIQUE(instrument,source,synthetic)
    );
    CREATE INDEX reports_cutoff ON reports(instrument,available_at);
    CREATE TABLE research_notes (
        id uuid PRIMARY KEY, report uuid NOT NULL REFERENCES reports,
        created timestamptz NOT NULL DEFAULT clock_timestamp(), model text NOT NULL,
        prompt_version text NOT NULL, status text NOT NULL, packet jsonb NOT NULL,
        response jsonb, reserved numeric(20,8) NOT NULL CHECK(reserved >= 0),
        charged numeric(20,8), usage jsonb
    );
    """)


def downgrade():
    op.execute("DROP TABLE research_notes, reports")
