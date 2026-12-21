"""Encrypted logical recovery for application tables. Never exports credentials or sessions."""
import hashlib
import importlib
import io
import json
import os
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile,ZIP_DEFLATED

from cryptography.fernet import Fernet
from alembic.migration import MigrationContext
from alembic.operations import Operations
from packages.core.db import engine,query
from packages.core.paper import engine as paper,ledger,market

# Dependency order is explicit. Auth sessions, rate limits and live heartbeat rows are transient.
TABLES="""instruments sessions snapshots bars actions jobs imports validation runs audit
market_imports market_events market_issues reports research_notes screen_profiles screen_schedule
screen_runs screen_cache lab_strategies lab_runs lab_trials lab_reviews paper_accounts
paper_approvals paper_sessions paper_orders paper_postings paper_events ops_plans ops_runs
ops_alerts ops_reviews ops_candidates ops_watch ops_settings trials trial_portfolios
trial_sessions trial_reviews trial_events""".split()


def folder():
    return Path(os.environ.get("AIQUANT_BACKUP_DIR",".local/recovery")).resolve()


def key_path():
    return Path(os.environ.get("AIQUANT_RECOVERY_KEY_FILE",".local/recovery.key")).resolve()


def cipher(create=False):
    path=key_path()
    if create and not path.exists():
        if any(folder().glob("aq-*.aqb")):
            raise ValueError("Existing backups require their original recovery key")
        path.parent.mkdir(parents=True,exist_ok=True)
        with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
            f.write(Fernet.generate_key())
    return Fernet(path.read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def export(c,table):
    with c.connection.driver_connection.cursor() as cursor:
        with cursor.copy(f'COPY (SELECT * FROM "{table}" ORDER BY ctid) TO STDOUT WITH CSV') as copy:
            return b"".join(bytes(chunk) for chunk in copy)


def tables(c):
    names=set(query(c,"SELECT tablename FROM pg_tables WHERE schemaname=current_schema()").scalars())
    return [t for t in TABLES if t in names]


def check(path):
    archive=ZipFile(io.BytesIO(cipher().decrypt(path.read_bytes())))
    meta=json.loads(archive.read("manifest.json"))
    for name,expected in meta["hashes"].items():
        if digest(archive.read(name))!=expected:
            raise ValueError("Archive integrity mismatch")
    return archive,meta


def snapshot(c,kind="session"):
    root=folder()
    root.mkdir(parents=True,exist_ok=True)
    query(c,"SET LOCAL TIME ZONE 'UTC'")
    revision=query(c,"SELECT version_num FROM alembic_version").scalar_one()
    meta=dict(revision=revision,kind=kind,hashes={},mode="paper",model="scripted")
    buf=io.BytesIO()
    with ZipFile(buf,"w",ZIP_DEFLATED) as archive:
        def put(name,data):
            meta["hashes"][name]=digest(data)
            archive.writestr(name,data)
        for table in tables(c):
            put(table+".csv",export(c,table))
        raw=Path(os.environ.get("AIQUANT_REVIEW_DIR",".local/review"))
        for file in [*raw.glob("*.pdf"),raw/"review.csv"]:
            if file.is_file() and not file.is_symlink():
                put("evidence/"+file.name,file.read_bytes())
        archive.writestr("manifest.json",json.dumps(meta))
    path=root/("aq-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")+"-"+kind+"-"+uuid4().hex+".aqb")
    tmp=path.with_suffix(".tmp")
    with tmp.open("xb") as f:
        f.write(cipher(True).encrypt(buf.getvalue()))
        f.flush()
        os.fsync(f.fileno())
    check(tmp)
    tmp.replace(path)
    return path


def retention(files):
    keep=set()
    for fmt,n in (("%Y-%m-%d",7),("%G-%V",4),("%Y-%m",3)):
        buckets={}
        for f in sorted(files,reverse=True):
            date=datetime.strptime(f.name.split("-")[1][:15],"%Y%m%dT%H%M%S")
            buckets.setdefault(date.strftime(fmt),f)
        keep.update(list(buckets.values())[:n])
    return keep


def prune(c):
    files={folder()/name for name in query(c,"""SELECT filename FROM ops_backups
        WHERE status='verified'""").scalars() if name and Path(name).name==name
           and name.startswith("aq-") and "-session-" in name and name.endswith(".aqb")}
    files={f for f in files if f.is_file() and not f.is_symlink()}
    for f in files-retention(files):
        f.unlink()
        query(c,"UPDATE ops_backups SET status='rotated' WHERE filename=:n",n=f.name)


def restore(c,path):
    """Load an empty target only. Match all table copies before disabling schedules."""
    archive,meta=check(path)
    if query(c,"SELECT 1 FROM pg_tables WHERE schemaname=current_schema() LIMIT 1").scalar():
        raise ValueError("Restore target must be empty")
    query(c,"SET LOCAL TIME ZONE 'UTC'")
    revision=meta["revision"]
    with Operations.context(MigrationContext.configure(c)):
        for f in sorted(Path("migrations/versions").glob("[0-9][0-9][0-9]_*.py")):
            migration=importlib.import_module("migrations.versions."+f.stem)
            migration.upgrade()
            if migration.revision==revision:
                break
        else:
            raise ValueError("Unsupported schema")
    query(c,"CREATE TABLE alembic_version(version_num varchar(32) PRIMARY KEY)")
    query(c,"INSERT INTO alembic_version VALUES(:r)",r=revision)
    names=tables(c)
    if set(names)!={name[:-4] for name in meta["hashes"] if "/" not in name and name.endswith(".csv")}:
        raise ValueError("Unexpected table inventory")
    query(c,"TRUNCATE "+",".join(names)+(",ops_backups" if "ops_runs" in names else ""))
    with c.connection.driver_connection.cursor() as cursor:
        for name in names:
            with cursor.copy(f'COPY "{name}" FROM STDIN WITH CSV') as copy:
                copy.write(archive.read(name+".csv"))
            if digest(export(c,name))!=meta["hashes"][name+".csv"]:
                raise ValueError("Restored data differs from backup")
    for t,col in query(c,"""SELECT table_name,column_name FROM information_schema.columns
            WHERE table_schema=current_schema() AND column_default LIKE 'nextval%'""").all():
        if t in names and col.isidentifier():
            query(c,f"""SELECT setval(pg_get_serial_sequence(:t,:col),
                coalesce(max("{col}"),1),max("{col}") IS NOT NULL) FROM "{t}" """,t=t,col=col)
    paired=set()
    if "trials" in names:
        from packages.core.trials.orchestrator import verify
        for trial in query(c,"SELECT * FROM trials").all():
            paired.update(a.id for a in verify(c,trial,full=True).values())
        query(c,"UPDATE trials SET state='Paused',due=NULL,retry=NULL WHERE state='Running'")
    count=0
    if "paper_accounts" in names:
        for uid in query(c,"SELECT id FROM paper_accounts").scalars().all():
            if not ledger.matches(c,paper.account(c,uid)):
                raise ValueError("Ledger replay failed")
            saved=query(c,"""SELECT * FROM paper_sessions WHERE account=:a
                          ORDER BY step DESC LIMIT 1""",a=uid).first()
            if saved and uid not in paired:
                regenerated=market.session(c,uid,saved.step,saved.scenario)
                if saved.day!=market.day(saved.step) or regenerated!=saved.evidence:
                    raise ValueError("Stored session replay mismatch")
            count+=1
    if "ops_plans" in names:
        query(c,"UPDATE ops_plans SET running=false,due=NULL")
        query(c,"UPDATE ops_runs SET status='paused' WHERE status='queued'")
    if "screen_schedule" in names:
        query(c,"UPDATE screen_schedule SET enabled=false")
    return count


def rehearse(c,path):
    # The new schema and its complete contents are rolled back, including on errors.
    with c.begin_nested() as tx:
        schema="restore_"+uuid4().hex
        query(c,"CREATE SCHEMA "+schema)
        query(c,"SET LOCAL search_path TO "+schema)
        count=restore(c,path)
        tx.rollback()
        return count


def backup_one():
    from .pipeline import alert
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c, c.begin():
        if not query(c,"SELECT pg_try_advisory_xact_lock(70702)").scalar():
            return False
        job=query(c,"""SELECT * FROM ops_backups WHERE status IN ('queued','checking')
                     AND retry<=now() ORDER BY id LIMIT 1 FOR UPDATE""").first()
        if not job:
            return False
        try:
            with c.begin_nested():
                if job.status=="checking":
                    path=folder()/job.filename
                    if path.parent!=folder() or digest(path.read_bytes())!=job.digest:
                        raise ValueError("Recovery file mismatch")
                    count=rehearse(c,path)
                    alert(c,None,"restored-"+str(job.id),"Information",f"Clean restore verified. {count} portfolio ledgers matched.")
                else:
                    path=snapshot(c)
                    alert(c,None,"backup-ok","Information","Encrypted backup verified.")
                query(c,"""UPDATE ops_backups SET status='verified',completed=clock_timestamp(),
                    error=NULL,filename=:n,digest=:h WHERE id=:id""",n=path.name,h=digest(path.read_bytes()),id=job.id)
                prune(c)
        except Exception as exc:
            query(c,"""UPDATE ops_backups SET status=CASE WHEN attempts>=2 THEN 'failed' ELSE status END,
                attempts=attempts+1,retry=now()+interval '30 seconds',error=:err WHERE id=:id""",
                err=type(exc).__name__,id=job.id)
            alert(c,None,"backup-failure","Critical","Recovery task failed. Inspect the backup directory and recovery key.")
        return True


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="Restore to an empty local application database")
    parser.add_argument("archive",type=Path)
    parser.add_argument("--apply",action="store_true",help="Restore into an empty database instead of rehearsing")
    args=parser.parse_args()
    with engine.begin() as c:
        if args.apply:
            archive,meta=check(args.archive)
            out=folder()/("restored-"+uuid4().hex)
            count=restore(c,args.archive)
            out.mkdir(parents=True)
            for name in meta["hashes"]:
                if name.startswith("evidence/"):
                    (out/Path(name).name).write_bytes(archive.read(name))
            print("Restored evidence directory",out)
        else:
            count=rehearse(c,args.archive)
        print("Recovery verified. Portfolios reconciled",count)
