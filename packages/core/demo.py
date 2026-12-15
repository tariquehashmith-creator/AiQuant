import hashlib
import json
from pathlib import Path
from uuid import uuid4

from packages.core.db import engine, query


class FakeModel:
    def explain(self, eligible, total):
        return f"{eligible} of {total} instruments have a closing price for the latest session."


def enqueue(key):
    with engine.begin() as c:
        uid = uuid4()
        created = query(c, """INSERT INTO jobs(id,key) VALUES(:uid,:key)
            ON CONFLICT DO NOTHING RETURNING id""", uid=uid, key=key).scalar()
        if created:
            audit(c, uid, "Coverage check queued")
            return uid
        return query(c, "SELECT id FROM jobs WHERE key=:key", key=key).scalar_one()


def audit(c, uid, event):
    query(c, "INSERT INTO audit(job,event) VALUES(:uid,:event)", uid=uid, event=event)


def validate(data):
    expected = {(s, d) for s in data["instruments"] for d in data["sessions"]}
    seen = set()
    for symbol, day, price in data["prices"]:
        slot = symbol, day
        if slot not in expected:
            raise ValueError("Unexpected slot")
        yield symbol, day, price, "Duplicate" if slot in seen else "Accepted"
        seen.add(slot)
    for symbol, day in sorted(expected - seen):
        yield symbol, day, None, "Missing"


def run(c, uid):
    raw = Path("fixtures/market.json").read_bytes()
    source = hashlib.sha256(raw).hexdigest()
    data = json.loads(raw)
    query(c, "INSERT INTO snapshots VALUES(:s,:raw) ON CONFLICT DO NOTHING", s=source, raw=raw)
    for symbol, name in data["instruments"].items():
        query(c, "INSERT INTO instruments VALUES(:s,:n) ON CONFLICT DO NOTHING", s=symbol, n=name)
    for day in data["sessions"]:
        query(c, "INSERT INTO sessions VALUES(:d) ON CONFLICT DO NOTHING", d=day)
    added = splits = 0
    rows = list(validate(data))
    for symbol, day, price, result in rows:
        if result == "Accepted":
            added += query(c, """INSERT INTO bars VALUES(:s,:d,:p,:h)
                ON CONFLICT DO NOTHING""", s=symbol, d=day, p=price, h=source).rowcount
    for symbol, day, split in data["splits"]:
        splits += query(c, """INSERT INTO actions VALUES(:s,:d,:n,:h)
            ON CONFLICT DO NOTHING""", s=symbol, d=day, n=split, h=source).rowcount
    query(c, "INSERT INTO imports VALUES(:uid,:h,:a,:b)", uid=uid, h=source, a=added, b=splits)
    audit(c, uid, f"Imported {added} new prices and {splits} new splits")
    for s, d, p, r in rows:
        query(c, """INSERT INTO validation(job,symbol,day,price,result)
            VALUES(:uid,:s,:d,:p,:r)""", uid=uid, s=s, d=d, p=p, r=r)
    latest = max(data["sessions"])
    screen = [dict(symbol=s, name=data["instruments"][s], price=p, eligible=r=="Accepted")
              for s, d, p, r in rows if d == latest and r != "Duplicate"]
    note = FakeModel().explain(sum(item["eligible"] for item in screen), len(screen))
    report = dict(screen=screen, latest=latest, note=note, actions=data["splits"])
    query(c, "INSERT INTO runs VALUES(:uid,:report)", uid=uid, report=json.dumps(report))
    audit(c, uid, "Latest-session screen complete")


def process_one():
    # Keep the claim and the short, offline import in one transaction.
    # A process death releases the lock and discards all uncommitted writes.
    with engine.begin() as c:
        job = query(c, """SELECT id,attempts FROM jobs WHERE status='queued' AND available<=now()
            ORDER BY created LIMIT 1 FOR UPDATE SKIP LOCKED""").first()
        if not job:
            return False
        try:
            with c.begin_nested():
                run(c, job.id)
            status = "complete"
        except Exception as exc:
            status = "failed" if job.attempts >= 2 else "queued"
            audit(c, job.id, f"Import rolled back ({type(exc).__name__}) • {status}")
        query(c, """UPDATE jobs SET attempts=attempts+1,status=:status,
            available=now()+interval '3 seconds' WHERE id=:uid""", uid=job.id, status=status)
        return True
