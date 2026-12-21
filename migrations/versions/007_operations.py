"""Opt-in portfolio automation, job history, incidents, experiments and recovery."""
from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    op.execute("""
    CREATE TABLE ops_plans(
      account uuid PRIMARY KEY REFERENCES paper_accounts, approval bigint NOT NULL REFERENCES paper_approvals,
      mode text NOT NULL CHECK(mode IN ('Manual','Scheduled','Accelerated')), running boolean NOT NULL,
      hybrid boolean NOT NULL, learning boolean NOT NULL, minutes integer NOT NULL CHECK(minutes BETWEEN 1 AND 1440),
      at_time time NOT NULL, due timestamptz, changed timestamptz DEFAULT clock_timestamp());
    CREATE TABLE ops_runs(
      id bigserial PRIMARY KEY, account uuid REFERENCES paper_accounts NOT NULL, step integer NOT NULL,
      mode text NOT NULL, due timestamptz NOT NULL, retry timestamptz NOT NULL,
      status text NOT NULL DEFAULT 'queued', attempts integer NOT NULL DEFAULT 0,
      stages jsonb NOT NULL DEFAULT '[]', screen jsonb NOT NULL DEFAULT '[]',
      summary jsonb, cost integer NOT NULL DEFAULT 0, error text, completed timestamptz,
      UNIQUE(account,step));
    CREATE INDEX ops_pending ON ops_runs(retry) WHERE status='queued';
    CREATE TABLE ops_alerts(
      id bigserial PRIMARY KEY, account uuid REFERENCES paper_accounts, code text NOT NULL,
      severity text NOT NULL, message text NOT NULL, occurrences integer NOT NULL DEFAULT 1,
      created timestamptz NOT NULL DEFAULT clock_timestamp(), updated timestamptz NOT NULL DEFAULT clock_timestamp(),
      acknowledged timestamptz, resolved timestamptz, resolution text);
    CREATE UNIQUE INDEX ops_dedup ON ops_alerts(code) WHERE resolved IS NULL;
    CREATE TABLE ops_reviews(
      id bigserial PRIMARY KEY, account uuid REFERENCES paper_accounts NOT NULL,
      step integer NOT NULL, findings jsonb NOT NULL, created timestamptz DEFAULT clock_timestamp(),
      UNIQUE(account,step));
    CREATE TABLE ops_candidates(
      id bigserial PRIMARY KEY, review bigint NOT NULL REFERENCES ops_reviews,
      slot integer NOT NULL CHECK(slot BETWEEN 1 AND 10), hypothesis text NOT NULL,
      strategy integer REFERENCES lab_strategies, baseline uuid REFERENCES lab_runs,
      development uuid REFERENCES lab_runs, validation uuid REFERENCES lab_runs, reference uuid REFERENCES lab_runs,
      decision text, decided timestamptz, UNIQUE(review,slot));
    CREATE TABLE ops_backups(
      id bigserial PRIMARY KEY, run bigint UNIQUE REFERENCES ops_runs, created timestamptz DEFAULT clock_timestamp(),
      completed timestamptz, status text NOT NULL DEFAULT 'queued', filename text, digest text,
      error text, attempts integer NOT NULL DEFAULT 0, retry timestamptz NOT NULL DEFAULT now());
    CREATE TABLE ops_watch(symbol text PRIMARY KEY);
    CREATE TABLE ops_settings(
      id boolean PRIMARY KEY DEFAULT true CHECK(id), daily int NOT NULL DEFAULT 200,
      monthly int NOT NULL DEFAULT 5000, severity jsonb NOT NULL DEFAULT '["Critical","High"]');
    INSERT INTO ops_settings DEFAULT VALUES;
    """)


def downgrade():
    op.execute("DROP TABLE ops_settings,ops_watch,ops_backups,ops_candidates,ops_reviews,ops_alerts,ops_runs,ops_plans")
