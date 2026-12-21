"""Local paper portfolios, approvals, order intents and balanced settlements."""
from alembic import op

revision = "006"
down_revision = "005"


def upgrade():
    op.execute("""
    CREATE TABLE paper_accounts(
        id uuid PRIMARY KEY, name text NOT NULL, policy jsonb NOT NULL,
        step integer NOT NULL DEFAULT -1, cash bigint NOT NULL CHECK(cash>=0),
        positions jsonb NOT NULL DEFAULT '{}', equity bigint NOT NULL, peak bigint NOT NULL,
        halt text NOT NULL DEFAULT '', risk text NOT NULL DEFAULT '', fresh boolean NOT NULL DEFAULT true,
        matched boolean NOT NULL DEFAULT true, created timestamptz NOT NULL DEFAULT clock_timestamp());
    CREATE TABLE paper_approvals(
        id bigserial PRIMARY KEY, account uuid NOT NULL REFERENCES paper_accounts,
        policy jsonb NOT NULL, effective integer NOT NULL, expires integer NOT NULL,
        approved timestamptz NOT NULL DEFAULT clock_timestamp(), revoked timestamptz,
        CHECK(expires>=effective));
    CREATE UNIQUE INDEX paper_active ON paper_approvals(account) WHERE revoked IS NULL;
    CREATE TABLE paper_sessions(
        account uuid NOT NULL REFERENCES paper_accounts, step integer NOT NULL,
        day date NOT NULL, scenario text NOT NULL, evidence jsonb NOT NULL, review jsonb NOT NULL,
        equity bigint NOT NULL, cash bigint NOT NULL, matched boolean NOT NULL,
        processed timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY(account,step), UNIQUE(account,day));
    CREATE TABLE paper_orders(
        id bigserial PRIMARY KEY, account uuid NOT NULL REFERENCES paper_accounts,
        approval bigint NOT NULL REFERENCES paper_approvals, version text NOT NULL,
        signal integer NOT NULL, due integer NOT NULL, symbol text NOT NULL,
        ordinal integer NOT NULL DEFAULT 1, proposal jsonb NOT NULL,
        side text NOT NULL CHECK(side IN ('Buy','Sell')), qty integer NOT NULL CHECK(qty>=0),
        reserved bigint NOT NULL CHECK(reserved>=0), locked integer NOT NULL CHECK(locked>=0),
        status text NOT NULL CHECK(status IN ('Proposed','Rejected','Queued','Partial','Filled','Cancelled','Expired')),
        reason text NOT NULL, created timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE(account,version,signal,symbol,ordinal), CHECK(due>signal),
        CHECK(status='Queued' OR (locked=0 AND reserved=0)));
    CREATE INDEX paper_queue ON paper_orders(account,status);
    CREATE TABLE paper_postings(
        id bigserial PRIMARY KEY, account uuid NOT NULL REFERENCES paper_accounts,
        step integer NOT NULL, intent bigint UNIQUE REFERENCES paper_orders,
        symbol text, shares integer NOT NULL, price bigint NOT NULL, cash bigint NOT NULL,
        securities bigint NOT NULL, fees bigint NOT NULL CHECK(fees>=0), capital bigint NOT NULL,
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        CHECK(cash+securities+fees+capital=0), CHECK(securities=price*shares),
        CHECK((intent IS NULL AND step=-1 AND shares=0 AND capital<0 AND fees=0)
           OR (intent IS NOT NULL AND step>=0 AND shares<>0 AND capital=0 AND price>0)));
    CREATE UNIQUE INDEX paper_funding ON paper_postings(account) WHERE intent IS NULL;
    CREATE TABLE paper_events(
        id bigserial PRIMARY KEY, account uuid NOT NULL REFERENCES paper_accounts,
        step integer NOT NULL, intent bigint REFERENCES paper_orders, event text NOT NULL,
        reason text NOT NULL, created timestamptz NOT NULL DEFAULT clock_timestamp());
    CREATE INDEX paper_timeline ON paper_events(account,id);
    """)


def downgrade():
    op.execute("DROP TABLE paper_events,paper_postings,paper_orders,paper_sessions,paper_approvals,paper_accounts")
