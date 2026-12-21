"""Authenticated local operations. Research and alerts have no execution authority."""
from datetime import time
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel,ConfigDict,Field,SecretStr

from packages.core.db import engine,query
from packages.core.lab.jobs import encode
from packages.core.ops import pipeline as ops,learning
from packages.core.paper import engine as paper,market


class Command(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Plan(Command):
    account: UUID
    approval: int
    mode: Literal["Manual","Scheduled","Accelerated"]
    minutes: int=Field(1,ge=1,le=1440)
    at: time=time(16)
    hybrid: bool=False
    learning: bool=False
    password: SecretStr


class Pause(Command):
    account: UUID


class Incident(Command):
    resolution: str | None=Field(None,min_length=3,max_length=300)


class Preferences(Command):
    daily: int=Field(ge=0,le=200)
    monthly: int=Field(ge=0,le=5000)
    severity: list[Literal["Critical","High","Warning","Information","Opportunity"]]=Field(max_length=5)
    password: SecretStr


class Choice(Command):
    decision: Literal["Shortlist","Reject"]
    password: SecretStr


def state(c,uid=None):
    def rows(sql,**kw):
        return [dict(r) for r in query(c,sql,**kw).mappings()]
    accounts=rows("""SELECT a.id,a.name,a.step,a.fresh,a.halt,a.risk,a.matched,a.equity,
        a.peak,a.cash,a.positions,p.mode,p.running,p.minutes,p.at_time,p.due,p.hybrid,p.learning,
        m.id AS approval,m.expires,a.policy->>'capital' AS capital
        FROM paper_accounts a LEFT JOIN ops_plans p ON a.id=p.account
        LEFT JOIN paper_approvals m ON a.id=m.account AND m.revoked IS NULL
        WHERE a.id NOT IN (SELECT account FROM trial_portfolios)
        ORDER BY a.created DESC""")
    current=next((r for r in accounts if r["id"]==uid),accounts[0] if accounts else None)
    uid=current["id"] if current else None
    if current:
        current["day"]=market.day(current["step"]) if current["step"]>=0 else None
        current["next"]=market.day(current["step"]+1)
    history=rows("""SELECT step,day,equity,cash,scenario,matched,review,processed FROM paper_sessions
        WHERE account=:a ORDER BY step DESC LIMIT 120""",a=uid)
    reviews=[dict(step=h["step"],day=h["day"],**h.pop("review")) for h in history]
    screen=query(c,"SELECT screen FROM ops_runs WHERE account=:a AND status='complete' ORDER BY step DESC LIMIT 1",a=uid).scalar()
    if not screen:
        screen=[dict(symbol=k,sector=v) for k,v in market.UNIVERSE.items()]
    runs=rows("""SELECT id,account,step,mode,due,retry,attempts,status,error,summary,stages,cost,completed,
        greatest(0,extract(epoch FROM now()-due))::int AS age FROM ops_runs
        WHERE account=:a ORDER BY id DESC LIMIT 60""",a=uid)
    alerts=rows("""SELECT * FROM ops_alerts ORDER BY (resolved IS NULL) DESC,
        (acknowledged IS NULL) DESC,updated DESC LIMIT 150""")
    candidates=rows(learning.COLUMNS+" WHERE r.account=:a ORDER BY t.id DESC LIMIT 30",a=uid)
    for candidate in candidates:
        candidate["gate"]=learning.evaluate(candidate)
    trial=query(c,"""SELECT t.id,t.name,t.state,t.completed,s.metrics FROM trials t
        LEFT JOIN trial_sessions s ON s.trial=t.id AND s.step=t.completed-1
        ORDER BY (t.state='Running') DESC,t.created DESC LIMIT 1""").mappings().first()
    return dict(trial=dict(trial) if trial else None,accounts=accounts,current=current,history=history[::-1],reviews=reviews,
        screen=screen,runs=runs,alerts=alerts,candidates=candidates,
        unread=query(c,"SELECT count(*) FROM ops_alerts WHERE acknowledged IS NULL AND resolved IS NULL").scalar(),
        budget=dict(ops.usage(c)),watch=query(c,"SELECT symbol FROM ops_watch ORDER BY symbol").scalars().all(),
        orders=rows("""SELECT id,symbol,side,qty,reserved,locked,reason,status,signal FROM paper_orders
            WHERE account=:a ORDER BY id DESC LIMIT 100""",a=uid),
        weekly=rows("SELECT * FROM ops_reviews WHERE account=:a ORDER BY id DESC LIMIT 20",a=uid),
        leading=rows("""SELECT s.name,s.version,r.id,r.summary->>'score' AS score
            FROM lab_runs r JOIN lab_strategies s ON r.strategy=s.id
            WHERE r.status='complete' AND r.options->>'period'='Development'
            AND r.options->>'method'='' AND r.options->>'scenario'='Standard'
            AND r.options->>'robust'='true' AND r.summary->>'score' IS NOT NULL
            ORDER BY (r.summary->>'score')::numeric DESC LIMIT 3"""),
        backups=rows("SELECT * FROM ops_backups ORDER BY id DESC LIMIT 25"),
        health=rows("SELECT service,at,at>now()-interval '45 seconds' AS online FROM heartbeat"),
        tasks=rows("""SELECT * FROM (
            SELECT 'Lab' AS source,id,status,created,attempts,error FROM lab_runs
            UNION ALL SELECT 'Screen',id,status,created,attempts,error FROM screen_runs
            UNION ALL SELECT 'Coverage',id,status,created,attempts,NULL FROM jobs
            ) q ORDER BY created DESC LIMIT 25"""),
        actual=query(c,"SELECT coalesce(sum(charged),0) FROM research_notes").scalar())


def router(authenticate):
    api=APIRouter(prefix="/ops")

    def verify(password):
        if not authenticate(password.get_secret_value()):
            raise HTTPException(403,"Re-enter your operator password")

    @api.get("")
    def read(account:UUID|None=None):
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            return state(c,account)

    @api.post("/configure")
    def configure(body:Plan):
        verify(body.password)
        try:
            with engine.begin() as c:
                ops.configure(c,body.account,body.mode,body.minutes,body.at,body.hybrid,body.learning,body.approval)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc
        return {"ok":True}

    @api.post("/pause")
    def pause(body:Pause):
        with engine.begin() as c:
            if not query(c,"""SELECT 1 FROM paper_accounts WHERE id=:a AND id NOT IN
                       (SELECT account FROM trial_portfolios) FOR UPDATE""",a=body.account).scalar():
                raise HTTPException(404)
            ops.pause(c,body.account,"Operator paused scheduler")
            paper.event(c,paper.account(c,body.account),"Pause","Operator paused scheduler")
        return {"ok":True}

    @api.post("/incidents/{uid}")
    def incident(uid:int,body:Incident):
        with engine.begin() as c:
            record=query(c,"SELECT * FROM ops_alerts WHERE id=:i AND resolved IS NULL FOR UPDATE",i=uid).first()
            if not record:
                raise HTTPException(404)
            if body.resolution is None:
                query(c,"UPDATE ops_alerts SET acknowledged=now() WHERE id=:i",i=uid)
            elif not body.resolution.strip() or (record.severity=="Critical" and not record.acknowledged):
                raise HTTPException(409,"Acknowledge critical incidents and document the resolution")
            else:
                query(c,"UPDATE ops_alerts SET resolved=now(),resolution=:r WHERE id=:i",i=uid,r=body.resolution)
        return {"ok":True}

    @api.post("/watch/{symbol}")
    def watch(symbol:str,enabled:bool):
        if symbol not in market.UNIVERSE:
            raise HTTPException(404)
        with engine.begin() as c:
            query(c,"INSERT INTO ops_watch VALUES(:s) ON CONFLICT DO NOTHING" if enabled else
                  "DELETE FROM ops_watch WHERE symbol=:s",s=symbol)
        return {"ok":True}

    @api.post("/settings")
    def settings(body:Preferences):
        verify(body.password)
        with engine.begin() as c:
            query(c,"SELECT pg_advisory_xact_lock(70701)")
            query(c,"UPDATE ops_settings SET daily=:d,monthly=:m,severity=:s",d=body.daily,
                  m=body.monthly,s=encode(body.severity))
        return {"ok":True}

    @api.post("/candidates/{uid}")
    def decision(uid:int,body:Choice):
        verify(body.password)
        try:
            with engine.begin() as c:
                learning.decide(c,uid,body.decision)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc
        return {"ok":True}

    @api.post("/backup")
    def backup():
        with engine.begin() as c:
            query(c,"SELECT pg_advisory_xact_lock(70703)")
            if not query(c,"SELECT 1 FROM ops_backups WHERE status='queued' LIMIT 1").scalar():
                query(c,"INSERT INTO ops_backups DEFAULT VALUES")
        return {"ok":True}

    @api.post("/rehearse/{uid}")
    def rehearse(uid:int):
        with engine.begin() as c:
            if not query(c,"""UPDATE ops_backups SET status='checking',attempts=0,retry=now()
                WHERE id=:i AND status='verified' RETURNING id""",i=uid).scalar():
                raise HTTPException(409,"Choose an available, verified archive")
        return {"ok":True}
    return api
