"""Isolated paired mandates and atomic, immutable forward observations."""
from alembic import op

revision = "008"
down_revision = "007"


def upgrade():
    op.execute("""
    CREATE TABLE trials(
        id uuid PRIMARY KEY, name text NOT NULL, config jsonb NOT NULL, fingerprint text NOT NULL,
        state text NOT NULL CHECK(state IN ('Running','Paused','Stopped','Blocked','Complete')),
        completed int NOT NULL DEFAULT 0 CHECK(completed BETWEEN 0 AND 60),
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        due timestamptz, retry timestamptz, attempts int NOT NULL DEFAULT 0,
        issue text NOT NULL DEFAULT '', evaluation jsonb, decision text, rationale text);
    CREATE INDEX trials_due ON trials(due) WHERE state='Running';
    CREATE TABLE trial_portfolios(
        trial uuid NOT NULL REFERENCES trials, side text NOT NULL CHECK(side IN ('Baseline','Astra')),
        account uuid NOT NULL UNIQUE REFERENCES paper_accounts, approval bigint UNIQUE NOT NULL REFERENCES paper_approvals,
        PRIMARY KEY(trial,side));
    CREATE TABLE trial_sessions(
        trial uuid REFERENCES trials, step int CHECK(step BETWEEN 0 AND 59), day date NOT NULL,
        phase text NOT NULL, scenario text NOT NULL, snapshot jsonb NOT NULL,
        recorded timestamptz NOT NULL DEFAULT clock_timestamp(), metrics jsonb NOT NULL,
        PRIMARY KEY(trial,step), UNIQUE(trial,day));
    CREATE TABLE trial_reviews(
        trial uuid, step int, summary jsonb NOT NULL,
        PRIMARY KEY(trial,step), FOREIGN KEY(trial,step) REFERENCES trial_sessions);
    CREATE TABLE trial_events(
        id bigserial PRIMARY KEY, trial uuid NOT NULL REFERENCES trials, session int NOT NULL,
        created timestamptz NOT NULL DEFAULT clock_timestamp(), kind text NOT NULL, note text NOT NULL);
    CREATE FUNCTION freeze_trial() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        RAISE EXCEPTION 'Frozen trial record';
    END $$;
    CREATE TRIGGER freeze_settings BEFORE UPDATE OF config,fingerprint ON trials
        FOR EACH ROW EXECUTE FUNCTION freeze_trial();
    CREATE TRIGGER freeze_pair BEFORE UPDATE OR DELETE ON trial_portfolios
        FOR EACH ROW EXECUTE FUNCTION freeze_trial();
    CREATE TRIGGER freeze_observation BEFORE UPDATE OR DELETE ON trial_sessions
        FOR EACH ROW EXECUTE FUNCTION freeze_trial();
    """)


def downgrade():
    op.execute("DROP TABLE trial_events,trial_reviews,trial_sessions,trial_portfolios,trials")
    op.execute("DROP FUNCTION freeze_trial()")
