"""Operator-only controls for the independent synthetic paper desk."""
from uuid import UUID
from typing import Literal

from fastapi import APIRouter,HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from packages.core.db import engine,query
from packages.core.paper import engine as paper
from packages.core.paper.market import POLICY, VERSION, SCENARIOS, day


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account: UUID


class Approval(Command):
    name: str = Field(min_length=1,max_length=64)
    fingerprint: str
    expected: int = Field(ge=-1)
    previous: int | None = None
    password: SecretStr


class Step(Command):
    step: int = Field(ge=0,le=100000)
    scenario: str = "Normal"


class Decision(Command):
    reason: str = Field(min_length=1,max_length=300)
    password: SecretStr | None = None
    order: int | None = None


def rows(c,sql,uid):
    return [dict(r) for r in query(c,sql,a=uid).mappings()]


def portfolio(uid):
    with engine.begin() as c:
        accounts = [dict(r) for r in query(c,"""SELECT id,name FROM paper_accounts
            WHERE id NOT IN (SELECT account FROM trial_portfolios) ORDER BY created DESC""").mappings()]
        data = dict(policy=POLICY,accounts=accounts,scenarios=SCENARIOS,first=day(0),last=day(POLICY["duration"]-1))
        if uid is None and not accounts:
            return data
        uid = uid or accounts[0]["id"]
        paper.standalone(c,uid)
        a = paper.account(c,uid)
        auth = paper.approval(c,a)
        latest = query(c,"SELECT max(id) FROM paper_approvals WHERE account=:a",a=uid).scalar()
        bars = query(c,"SELECT evidence FROM paper_sessions WHERE account=:a AND step=:step",
                     a=uid,step=a.step).scalar() or {}
        holdings = [dict(symbol=s,qty=q,price=bars[s]["close"],sector=bars[s]["sector"])
                    for s,q in sorted(a.positions.items()) if s in bars]
        data.update(account=vars(a),holdings=holdings,previous=latest,
            active=bool(auth and auth.expires>a.step and auth.policy==POLICY and a.policy==POLICY),
            expiry=day(auth.expires) if auth else None,next=day(a.step+1),
            today=day(a.step) if a.step>=0 else None,renewal=day(a.step+POLICY["duration"]),
            reserved=sum(o.reserved for o in paper.queued(c,a)))
        data["orders"] = rows(c,"""SELECT o.*,p.price,p.fees,abs(p.shares) AS filled,p.cash AS delta
            FROM paper_orders o LEFT JOIN paper_postings p ON p.intent=o.id
            WHERE o.account=:a ORDER BY o.id DESC LIMIT 150""",uid)
        for order in data["orders"]:
            order.update(signal_day=day(order["signal"]),due_day=day(order["due"]))
        data["sessions"] = rows(c,"""SELECT step,day,scenario,equity,cash,matched,review,processed
            FROM paper_sessions WHERE account=:a ORDER BY step DESC LIMIT 60""",uid)
        data["events"] = rows(c,"""SELECT * FROM paper_events WHERE account=:a ORDER BY id DESC LIMIT 150""",uid)
        data["postings"] = rows(c,"""SELECT * FROM paper_postings WHERE account=:a ORDER BY id DESC LIMIT 150""",uid)
        return data


def paper_router(authenticate):
    router = APIRouter()

    def verify(password):
        if not password or not authenticate(password.get_secret_value()):
            raise HTTPException(403,"Re-enter your operator password")

    def write(fn,*args):
        try:
            with engine.begin() as c:
                fn(c,*args)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc
        return {"ok":True}

    @router.get("/portfolio")
    def dashboard(account: UUID | None = None):
        try:
            return portfolio(account)
        except ValueError as exc:
            raise HTTPException(404,str(exc)) from exc

    @router.post("/strategies/{version}/approve")
    def approve(version:str,body:Approval):
        if version!=VERSION:
            raise HTTPException(404,"Unknown paper version")
        verify(body.password)
        return write(paper.approve,body.account,body.name,body.fingerprint,body.expected,body.previous)

    @router.post("/paper/advance")
    def advance(body:Step):
        return write(paper.advance,body.account,body.step,body.scenario)

    @router.post("/paper/{action}")
    def control(action:Literal["halt","revoke","cancel","restore","resume","reconcile"],body:Decision):
        if not body.reason.strip():
            raise HTTPException(422,"Provide a reason")
        if action in ("resume","restore"):
            verify(body.password)
        return write(paper.control,body.account,action,body.reason.strip(),body.order)

    @router.get("/paper/{account}/sessions/{step}")
    def evidence(account:UUID,step:int):
        with engine.connect() as c:
            row=query(c,"SELECT * FROM paper_sessions WHERE account=:a AND step=:t",a=account,t=step).mappings().first()
            if not row:
                raise HTTPException(404)
            return dict(row)

    return router
