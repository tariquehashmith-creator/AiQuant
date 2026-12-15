from alembic import op

revision = "001"
down_revision = None

def upgrade():
    op.execute("""
    CREATE TABLE instruments(symbol text PRIMARY KEY, name text NOT NULL);
    CREATE TABLE sessions(day date PRIMARY KEY);
    CREATE TABLE snapshots(hash text PRIMARY KEY, raw_data bytea NOT NULL);
    CREATE TABLE bars(symbol text REFERENCES instruments, day date REFERENCES sessions,
      price numeric(16,2) NOT NULL CHECK(price>0), source text REFERENCES snapshots, PRIMARY KEY(symbol,day));
    CREATE TABLE actions(symbol text REFERENCES instruments, day date REFERENCES sessions,
      split integer NOT NULL CHECK(split>1), source text REFERENCES snapshots, PRIMARY KEY(symbol,day));
    CREATE TABLE jobs(id uuid PRIMARY KEY, key text UNIQUE NOT NULL, status text NOT NULL DEFAULT 'queued',
      created timestamptz DEFAULT clock_timestamp(), attempts integer DEFAULT 0, available timestamptz DEFAULT now());
    CREATE TABLE imports(id uuid PRIMARY KEY REFERENCES jobs, source text REFERENCES snapshots,
      added int NOT NULL, splits int NOT NULL);
    CREATE TABLE validation(id bigserial PRIMARY KEY, job uuid REFERENCES imports, symbol text, day date,
      price numeric(16,2), result text NOT NULL);
    CREATE TABLE runs(id uuid PRIMARY KEY REFERENCES imports, report jsonb NOT NULL);
    CREATE TABLE audit(id bigserial PRIMARY KEY, job uuid REFERENCES jobs, event text, at timestamptz DEFAULT clock_timestamp());
    CREATE INDEX audit_job ON audit(job,id);
    CREATE TABLE logins(token text PRIMARY KEY, expires timestamptz NOT NULL);
    CREATE TABLE failures(at timestamptz DEFAULT now());
    CREATE TABLE heartbeat(service text PRIMARY KEY, at timestamptz DEFAULT now());
    """)

def downgrade():
    op.execute("DROP TABLE heartbeat, failures, logins, audit, runs, validation, imports, jobs, actions, bars, snapshots, sessions, instruments")
