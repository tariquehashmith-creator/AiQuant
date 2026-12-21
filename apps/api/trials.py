"""Authenticated operator trial interface. No provider or broker calls."""
from datetime import time
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,HTTPException,Response
from pydantic import BaseModel,ConfigDict,Field,SecretStr

from packages.core.db import engine,query
from packages.core.trials import orchestrator as run, comparison, scoring, reports


class Launch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id: UUID
    name: str=Field(min_length=1,max_length=64)
    mode: Literal["Manual","Accelerated","Scheduled"]
    minutes: int=Field(ge=1,le=1440)
    at: time
    seed: int=Field(ge=0,le=2147483647)
    expected: str
    password: SecretStr


class Action(BaseModel):
    model_config=ConfigDict(extra="forbid")
    action: Literal["Pause","Resume","Stop","Advance","Release","Decide"]
    expected: int=Field(ge=0,le=60)
    side: Literal["Baseline","Astra"]|None=None
    decision: Literal["Continue","Extend","Revise","Retire"]|None=None
    reason: str=Field(default="",max_length=300)
    password: SecretStr|None=None


def details(c,uid):
    t=run.get(c,uid,False)
    rows,weeks=comparison.history(c,uid)
    pair={p.side:p.account for p in run.accounts(c,uid)}
    accounts={side:dict(query(c,"""SELECT equity,cash,risk,matched,step,fresh,positions,peak
        FROM paper_accounts WHERE id=:id""",id=account).mappings().one()) for side,account in pair.items()}
    report=scoring.report(rows,weeks)
    integrity=""
    try:
        # The repeatable-read snapshot already pins both legs to the same close.
        run.verify(c,t,lock=False)
        if t.state=="Complete":
            report=scoring.report(rows,weeks,True)
            if t.evaluation!=report:
                raise ValueError("Evaluation mismatch")
    except ValueError as error:
        integrity=str(error)
        report=scoring.report(rows,weeks)
    events=[dict(r) for r in query(c,"""SELECT * FROM trial_events WHERE trial=:id ORDER BY id DESC""",
                                  id=uid).mappings()]
    trial=dict(t._mapping)
    trial.pop("evaluation")
    return dict(trial=trial,accounts=accounts,days=rows,weeks=weeks,events=events,report=report,
                integrity=integrity,interventions=comparison.interventions(c,uid),
                candidates=comparison.candidates(c,pair["Astra"]))


def router(authenticate):
    api=APIRouter(prefix="/trials")

    def verify(password):
        if not password or not authenticate(password.get_secret_value()):
            raise HTTPException(403,"Re-enter your operator password")

    @api.get("")
    def index(trial:UUID|None=None):
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            trials=[dict(r) for r in query(c,"""SELECT id,name,state,completed FROM trials
                ORDER BY (state='Running') DESC,created DESC""").mappings()]
            mandate=run.mandate()
            uid=trial or (trials[0]["id"] if trials else None)
            if uid and not any(r["id"]==uid for r in trials):
                raise HTTPException(404,"Unknown trial")
            return dict(trials=trials,mandate=mandate,expected=run.fingerprint(mandate),
                        current=details(c,uid) if uid else None)

    @api.post("")
    def create(body:Launch):
        verify(body.password)
        try:
            with engine.begin() as c:
                run.activate(c,body.id,body.name,body.mode,body.minutes,body.at,body.seed,body.expected)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc
        return {"id":body.id}

    @api.post("/{uid}")
    def control(uid:UUID,body:Action):
        if body.action in ("Release","Resume","Decide"):
            verify(body.password)
        try:
            with engine.begin() as c:
                run.command(c,uid,body.action,body.expected,body.reason.strip(),body.side,body.decision)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc
        return {"id":uid}

    @api.get("/{uid}/sessions/{step}")
    def evidence(uid:UUID,step:int):
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            row=query(c,"SELECT * FROM trial_sessions WHERE trial=:id AND step=:s",id=uid,s=step).mappings().first()
            if not row:
                raise HTTPException(404,"Session has not been revealed")
            result=dict(row)
            for p in run.accounts(c,uid):
                def rows(sql):
                    return [dict(r) for r in query(c,sql,a=p.account,s=step).mappings()]
                result[p.side]=dict(approval=p.approval,review=rows(
                    "SELECT review,processed FROM paper_sessions WHERE account=:a AND step=:s")[0],
                    orders=rows("""SELECT * FROM paper_orders WHERE account=:a
                        AND (signal=:s OR due=:s) ORDER BY id"""),
                    ledger=rows("SELECT * FROM paper_postings WHERE account=:a AND step=:s ORDER BY id"),
                    checks=rows("SELECT * FROM paper_events WHERE account=:a AND step=:s ORDER BY id"))
            return result

    @api.get("/{uid}/export/{format}")
    def export(uid:UUID,format:Literal["pdf","csv"]):
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            if not query(c,"SELECT 1 FROM trials WHERE id=:id",id=uid).scalar():
                raise HTTPException(404)
            data=details(c,uid)
        if data["integrity"]:
            raise HTTPException(409,"Resolve the trial integrity alert first")
        if format=="pdf" and data["trial"]["state"]!="Complete":
            raise HTTPException(409,"Complete the trial before exporting the evaluation")
        return Response(reports.pdf(data) if format=="pdf" else reports.csv_bytes(data),
            media_type="application/pdf" if format=="pdf" else "text/csv",
            headers={"Content-Disposition":f'attachment; filename="trial-{uid}.{format}"'})
    return api
