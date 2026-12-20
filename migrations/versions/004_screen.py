"""Versioned local screening inputs, queue, cache and immutable run results."""
from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""
        CREATE TABLE screen_profiles (
            id serial PRIMARY KEY, name text NOT NULL, version integer NOT NULL,
            settings jsonb NOT NULL, UNIQUE(name,version)
        );
        INSERT INTO screen_profiles(name,version,settings) VALUES
            ('Balanced',1,'{"name":"Balanced","weights":[35,30,20,15]}'),
            ('Conservative',1,'{"name":"Conservative","weights":[45,15,25,15]}'),
            ('Aggressive',1,'{"name":"Aggressive","weights":[20,50,15,15]}');
        CREATE TABLE screen_schedule (
            singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
            enabled boolean NOT NULL DEFAULT true, at_time time NOT NULL DEFAULT '16:00',
            profile integer NOT NULL REFERENCES screen_profiles, last_session date
        );
        INSERT INTO screen_schedule(profile) VALUES(1);
        CREATE TABLE screen_runs (
            id uuid PRIMARY KEY, request_key text UNIQUE NOT NULL,
            session_day date NOT NULL, mode text NOT NULL, symbol text,
            profile integer NOT NULL REFERENCES screen_profiles, config jsonb NOT NULL,
            created timestamptz DEFAULT clock_timestamp() NOT NULL,
            status text NOT NULL DEFAULT 'queued', attempts integer NOT NULL DEFAULT 0,
            stage integer NOT NULL DEFAULT 0, due timestamptz NOT NULL DEFAULT now(),
            completed timestamptz, source text REFERENCES snapshots, result jsonb, error text
        );
        CREATE INDEX screen_queue ON screen_runs(created) WHERE status='queued';
        CREATE TABLE screen_cache (key text PRIMARY KEY, response jsonb NOT NULL);
    """)


def downgrade():
    op.execute("DROP TABLE screen_cache,screen_runs,screen_schedule,screen_profiles")
