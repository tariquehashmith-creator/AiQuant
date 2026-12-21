-- Apply as the migration owner in a dedicated PostgreSQL database.
-- Provision the unprivileged login aq_runtime separately.
CREATE SCHEMA aq_real;
REVOKE ALL ON SCHEMA aq_real FROM PUBLIC;
GRANT USAGE ON SCHEMA aq_real TO aq_runtime;
SET LOCAL search_path TO aq_real;
CREATE TABLE settings(
 id boolean PRIMARY KEY DEFAULT true CHECK(id), version int NOT NULL DEFAULT 1,
 auto boolean DEFAULT false, paid boolean DEFAULT false, unattended boolean DEFAULT false,
 rehearsal boolean NOT NULL DEFAULT false, approved text, last_backup timestamptz, backed_market uuid);
INSERT INTO settings DEFAULT VALUES;
CREATE TABLE imports(
 id uuid PRIMARY KEY, kind text NOT NULL, digest text NOT NULL, raw bytea NOT NULL,
 rights jsonb NOT NULL, payload jsonb NOT NULL, created timestamptz DEFAULT clock_timestamp(),
 reviewed timestamptz, UNIQUE(kind,digest));
CREATE TABLE runs(
 id uuid PRIMARY KEY, kind text NOT NULL, source uuid REFERENCES imports,
 fingerprint text NOT NULL UNIQUE, result jsonb NOT NULL,
 created timestamptz DEFAULT clock_timestamp());
CREATE TABLE calls(
 id uuid PRIMARY KEY, source uuid NOT NULL REFERENCES imports, role text NOT NULL,
 fingerprint text NOT NULL, model text NOT NULL, packet jsonb NOT NULL,
 reserved numeric(20,9) NOT NULL CHECK(reserved>0), charged numeric(20,9) CHECK(charged>=0),
 status text NOT NULL, usage jsonb, response jsonb, elapsed int,
 created timestamptz DEFAULT clock_timestamp());
CREATE UNIQUE INDEX duplicate_guard ON calls(fingerprint) WHERE status IN ('Reserved','Complete','Uncertain');
CREATE TABLE jobs(
 id uuid PRIMARY KEY, job text NOT NULL, label text NOT NULL, status text NOT NULL,
 detail text NOT NULL, created timestamptz DEFAULT clock_timestamp(), UNIQUE(job,label));
CREATE TABLE books(
 id uuid PRIMARY KEY, mandate jsonb NOT NULL, opened timestamptz DEFAULT clock_timestamp(),
 stopped boolean DEFAULT false, risk boolean DEFAULT false, reviewed date);
CREATE TABLE sessions(
 book uuid REFERENCES books, day date NOT NULL, source uuid REFERENCES imports,
 state jsonb NOT NULL, created timestamptz DEFAULT clock_timestamp(), PRIMARY KEY(book,day));
CREATE TABLE audit(
 id uuid PRIMARY KEY, event text NOT NULL, details jsonb NOT NULL,
 created timestamptz DEFAULT clock_timestamp());
DO $policies$
DECLARE rel text;
BEGIN
 FOREACH rel IN ARRAY ARRAY['settings','imports','runs','calls','jobs','books','sessions','audit'] LOOP
  EXECUTE format('REVOKE ALL ON aq_real.%I FROM PUBLIC, aq_runtime',rel);
  IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='anon') THEN
    EXECUTE format('REVOKE ALL ON aq_real.%I FROM anon',rel);
  END IF;
  IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN
    EXECUTE format('REVOKE ALL ON aq_real.%I FROM authenticated',rel);
  END IF;
  EXECUTE format('ALTER TABLE aq_real.%I ENABLE ROW LEVEL SECURITY',rel);
  EXECUTE format('CREATE POLICY operator_only ON aq_real.%I TO aq_runtime USING (true) WITH CHECK (true)',rel);
  EXECUTE format('GRANT SELECT,INSERT ON aq_real.%I TO aq_runtime',rel);
 END LOOP;
END $policies$;
REVOKE INSERT ON settings FROM aq_runtime;
GRANT UPDATE(auto,paid,unattended,approved,last_backup,backed_market) ON settings TO aq_runtime;
GRANT UPDATE(reviewed) ON imports TO aq_runtime;
GRANT UPDATE(charged,status,usage,response,elapsed) ON calls TO aq_runtime;
GRANT UPDATE(stopped,risk,reviewed) ON books TO aq_runtime;
GRANT UPDATE(status,detail) ON jobs TO aq_runtime;
