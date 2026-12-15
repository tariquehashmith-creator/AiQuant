"""Append-only market datasets. Keep M1 fixtures separate."""
from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""
    CREATE TABLE market_imports (
        id uuid PRIMARY KEY,
        source text NOT NULL REFERENCES snapshots(hash),
        provider jsonb NOT NULL,
        ingested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE(source,provider)
    );
    CREATE TABLE market_events (
        dataset uuid REFERENCES market_imports,
        line integer NOT NULL,
        kind text NOT NULL,
        instrument text NOT NULL,
        event_at timestamptz NOT NULL,
        available_at timestamptz NOT NULL,
        payload jsonb NOT NULL,
        PRIMARY KEY(dataset,line)
    );
    CREATE INDEX market_lookup ON market_events(dataset,instrument,available_at);
    CREATE TABLE market_issues (
        dataset uuid REFERENCES market_imports,
        line integer NOT NULL,
        reason text NOT NULL,
        PRIMARY KEY(dataset,line)
    );
    """)


def downgrade():
    op.execute("DROP TABLE market_issues, market_events, market_imports")
