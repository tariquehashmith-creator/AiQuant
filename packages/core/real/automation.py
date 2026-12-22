"""IST local inbox and daily review. No polling external providers."""
from datetime import datetime
import json
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import store, financials, market, simulation, research, recovery
from .store import query

PLAN={"08:30":"Health","09:00":"Filings","16:00":"Market","16:15":"Coverage",
      "16:30":"Screen","16:45":"Backtest","17:00":"Committee","17:30":"Paper","18:00":"Backup"}


class Permission(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    source: str=Field(min_length=4,max_length=300)
    storage: StrictBool
    automation: StrictBool=False
    external: StrictBool=False
    openrouter: StrictBool=False


def ingest(c,kind,raw,meta,automatic=False):
    if not 0<len(raw)<=8_000_000:
        raise ValueError("Files must be nonempty and at most 8 MB")
    rights=Permission.model_validate(meta["rights"])
    if not rights.storage or (automatic and not rights.automation):
        raise ValueError("Source permissions required")
    if kind=="Market":
        if rights.external or rights.openrouter:
            raise ValueError("Market data may only be processed internally")
        return market.stage(c,raw,rights.model_dump())
    if kind!="Filing":
        raise ValueError("Unsupported source")
    payload=financials.extract(raw,**meta["statement"])
    return market.save(c,kind,raw,rights.model_dump(),payload)


def scan(kind):
    if kind=="Filings":
        kind="Filing"
    cfg=store.config()
    if not cfg.inbox or not Path(cfg.inbox).is_dir():
        raise ValueError("Inbox unavailable")
    root=Path(cfg.inbox).resolve()
    added=0
    for path in sorted(root.iterdir()):
        if path.suffix.lower() not in ((".csv",) if kind=="Market" else (".pdf",".xml",".xbrl")):
            continue
        side=path.with_name(path.name+".json")
        if (not side.exists() or path.is_symlink() or side.is_symlink() or path.resolve().parent!=root
                or side.resolve().parent!=root):
            continue
        if path.stat().st_size>8_000_000 or side.stat().st_size>32000:
            raise ValueError("Inbox limit exceeded")
        raw=path.read_bytes()
        with store.transaction() as c:
            if query(c,"SELECT 1 FROM imports WHERE kind=:k AND digest=:d",k=kind,d=store.digest(raw)).scalar():
                continue
            ingest(c,kind,raw,json.loads(side.read_text(encoding="utf-8-sig")),True)
            added+=1
        if added>=20:
            break
    return f"{added} staged for manual review"


def execute(job,now):
    if job=="Backup":
        return recovery.backup()
    if job in ("Filings","Market"):
        return scan(job)
    with store.transaction() as c:
        if job=="Health":
            return "Runtime role and schema verified"
        if job=="Paper":
            return simulation.settle(c,now)
        data=market.latest(c)
        today=str(now.date())
        if not data or today not in data.payload["days"]:
            raise ValueError("Today's verified calendar entry required")
        if data.payload["days"][today]["holiday"]:
            return "Confirmed holiday"
        if job=="Coverage":
            return "Complete"
        if job in ("Screen","Backtest"):
            return str(simulation.analyze(c,job)["id"])
        if store.config().free:
            return "Free reviews are manual only"
        if not query(c,"SELECT unattended AND paid AND auto FROM settings").scalar():
            return "Unattended spending off"
        candidates=[]
        for row in market.screen(market.sessions(data)):
            item=query(c,"""SELECT id,rights FROM imports WHERE kind='Filing' AND reviewed IS NOT NULL
                AND payload->>'symbol'=:symbol ORDER BY payload->>'period' DESC,reviewed DESC LIMIT 1""",
                symbol=row["symbol"]).first()
            if item and item.rights["external"] and item.rights["automation"]:
                candidates.append(item.id)
    for uid in candidates[:5]:
        research.committee(uid,True)
    return f"{min(5,len(candidates))} committee reviews"


def tick(now=None):
    if not store.config().real_url:
        return
    now=now or datetime.now(market.IST)
    day=str(now.date())
    with store.transaction() as c:
        if not query(c,"SELECT pg_try_advisory_xact_lock(55004)").scalar():
            return
        if not query(c,"SELECT auto FROM settings").scalar():
            return
        query(c,"""UPDATE jobs SET status='Interrupted',detail='Check evidence before manual retry'
            WHERE status='Running' AND created<now()-interval '30 minutes'""")
        if query(c,"SELECT 1 FROM jobs WHERE status='Running' LIMIT 1").scalar():
            return
        for at,job in PLAN.items():
            if at>now.strftime("%H:%M"):
                break
            uid=uuid4()
            if query(c,"""INSERT INTO jobs VALUES(:i,:j,:d,'Running','',now())
                ON CONFLICT DO NOTHING RETURNING id""",i=uid,j=job,d=day).scalar():
                break
        else:
            return
        if at>now.strftime("%H:%M"):
            return
    try:
        detail=execute(job,now)
        status="Complete"
    except Exception as exc:
        detail="Check source, permissions and readiness · "+type(exc).__name__
        status="Blocked"
    with store.transaction() as c:
        query(c,"UPDATE jobs SET status=:s,detail=:d WHERE id=:id",s=status,d=detail,id=uid)
    return True
