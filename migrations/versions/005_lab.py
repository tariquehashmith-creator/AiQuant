"""Immutable strategy versions, deduplicated experiments and operator decisions."""
from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""
    CREATE TABLE lab_strategies(
        id serial PRIMARY KEY, name text NOT NULL, version integer NOT NULL,
        config jsonb NOT NULL, fingerprint text NOT NULL, created timestamptz NOT NULL DEFAULT now(),
        UNIQUE(name,version), UNIQUE(name,fingerprint));
    CREATE TABLE lab_runs(
        id uuid PRIMARY KEY, strategy int REFERENCES lab_strategies NOT NULL,
        fingerprint text UNIQUE NOT NULL, engine text NOT NULL, options jsonb NOT NULL,
        status text NOT NULL DEFAULT 'queued', created timestamptz NOT NULL DEFAULT clock_timestamp(),
        attempts int NOT NULL DEFAULT 0, completed timestamptz, error text, summary jsonb, report bytea);
    CREATE INDEX lab_queue ON lab_runs(created) WHERE status='queued';
    CREATE UNIQUE INDEX lab_one_final ON lab_runs(strategy) WHERE options->>'period'='Final';
    CREATE TABLE lab_trials(
        run uuid REFERENCES lab_runs NOT NULL, trial int NOT NULL, detail jsonb NOT NULL,
        PRIMARY KEY(run,trial));
    CREATE TABLE lab_reviews(
        id serial PRIMARY KEY, run uuid REFERENCES lab_runs NOT NULL,
        decision text NOT NULL, created timestamptz NOT NULL DEFAULT clock_timestamp());
    """)


def downgrade():
    op.execute("DROP TABLE lab_reviews,lab_trials,lab_runs,lab_strategies")
