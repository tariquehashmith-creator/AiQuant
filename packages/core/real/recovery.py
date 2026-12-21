"""Encrypted logical snapshots and byte-for-byte replay into temporary tables."""
import io
import json
import os
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED
from cryptography.fernet import Fernet
from . import store
from .store import query, digest, encode, TABLES


def folder():
    if store.config().local_fixture:
        return Path(os.environ["AIQUANT_BACKUP_DIR"])/"real"
    return Path(".local/real")


def cipher(create=False):
    root=folder()
    path=root/"recovery.key"
    if create and not path.exists():
        if any(root.glob("*.aqb")):
            raise ValueError("Original recovery key required")
        with path.open("xb") as f:
            f.write(Fernet.generate_key())
    return Fernet(path.read_bytes())


def export(cur,table,name):
    order="book,day" if table=="sessions" else "id"
    with cur.copy(f"COPY (SELECT * FROM {name} ORDER BY {order}) TO STDOUT WITH CSV") as cp:
        return b"".join(bytes(chunk) for chunk in cp)


def replay(c,path,temporary=True):
    query(c,"SET LOCAL TIME ZONE 'UTC'")
    with ZipFile(io.BytesIO(cipher().decrypt(path.read_bytes()))) as z, c.connection.driver_connection.cursor() as cur:
        manifest=json.loads(z.read("manifest"))
        if manifest["version"]!=1 or manifest["fixture"]!=store.config().local_fixture:
            raise ValueError("Wrong backup type")
        for table in TABLES:
            name="aq_real."+table
            if temporary:
                temporary_name=f"tmp_{table}_{uuid4().hex}"
                cur.execute(f"CREATE TEMP TABLE {temporary_name} (LIKE {name} INCLUDING ALL) ON COMMIT DROP")
                name="pg_temp."+temporary_name
            data=z.read(table)
            if digest(data)!=manifest[table]:
                raise ValueError("Backup integrity failure")
            with cur.copy(f"COPY {name} FROM STDIN WITH CSV") as cp:
                cp.write(data)
            if export(cur,table,name)!=data:
                raise ValueError("Recovery mismatch")
    if not temporary:
        query(c,"UPDATE settings SET auto=false,paid=false,unattended=false,approved=NULL,last_backup=NULL")
        query(c,"UPDATE books SET stopped=true")
        store.audit(c,"Recovered into new workspace",archive=path.name)


def backup():
    root=folder()
    root.mkdir(parents=True,exist_ok=True)
    path=root/(uuid4().hex+".aqb")
    buf=io.BytesIO()
    with store.transaction(True) as c, ZipFile(buf,"w",ZIP_DEFLATED) as z:
        started=query(c,"SELECT clock_timestamp()").scalar_one()
        snapshot=query(c,"SELECT id FROM imports WHERE kind='Market' AND reviewed IS NOT NULL ORDER BY reviewed DESC LIMIT 1").scalar()
        query(c,"SET LOCAL TIME ZONE 'UTC'")
        manifest={"version":1,"fixture":store.config().local_fixture}
        with c.connection.driver_connection.cursor() as cur:
            for table in TABLES:
                data=export(cur,table,"aq_real."+table)
                z.writestr(table,data)
                manifest[table]=digest(data)
        z.writestr("manifest",encode(manifest))
    blob=cipher(True).encrypt(buf.getvalue())
    with path.open("xb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    with store.transaction() as c:
        replay(c,path)
        query(c,"UPDATE settings SET last_backup=:t,backed_market=:s WHERE last_backup IS NULL OR last_backup<=:t",
              t=started,s=snapshot)
        store.audit(c,"Encrypted snapshot replayed",archive=path.name,sha256=digest(blob))
    return path.name


def main():
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=("install","check","backup","restore"))
    p.add_argument("--archive",type=Path)
    args=p.parse_args()
    cfg=store.config()
    if args.command=="check":
        with store.transaction(True):
            return "Runtime isolation verified"
    if args.command=="backup":
        return backup()
    db=store.make_db(os.environ["AIQ_MIGRATION_URL"],False,cfg.ca_file)
    with db.begin() as c:
        store.install(c)
        if args.command=="restore":
            query(c,"DELETE FROM settings")
            replay(c,args.archive,False)
    return "Schema ready. Run check with the runtime role."


if __name__=="__main__":
    try:
        print(main())
    except Exception as exc:
        raise SystemExit("Real workspace operation failed ("+type(exc).__name__+")") from None
