import json
import zlib
from uuid import UUID
from typing import Literal
from fastapi import APIRouter,HTTPException,Query
from packages.core.db import engine,query
from packages.core.lab.schema import (Strategy,Strict,templates,FEATURES,OPERATORS,SIZING,
                                      SCENARIOS,METHODS,SYMBOLS)
from packages.core.lab.jobs import save,submit,RunOptions,ENGINE

router=APIRouter(prefix="/lab")


@router.get("")
def workspace():
    with engine.connect() as c:
        versions=query(c,"SELECT id,name,version,config,created FROM lab_strategies ORDER BY id DESC")
        return dict(templates=templates(),versions=[dict(v) for v in versions.mappings()],
                    features=FEATURES,operators=OPERATORS,sizing=SIZING,scenarios=SCENARIOS,
                    methods=METHODS,symbols=SYMBOLS,engine=ENGINE)


@router.post("/validate")
def validate(body:Strategy):
    return {"valid":True}


@router.post("/strategies")
def create(body:Strategy):
    with engine.begin() as c:
        return {"id":save(c,body)}


@router.post("/runs",status_code=202)
def run(body:RunOptions):
    with engine.begin() as c:
        try:
            return {"id":submit(c,body)}
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc


COLUMNS="""r.id,r.strategy,r.options,r.status,r.engine,r.created,r.completed,r.error,r.attempts,
    r.summary,r.fingerprint,s.name,s.version,
    (SELECT count(*) FROM lab_trials WHERE run=r.id AND detail->>'status' IN ('complete','failed')) AS progress,
    (SELECT decision FROM lab_reviews WHERE run=r.id ORDER BY id DESC LIMIT 1) AS review"""


@router.get("/runs")
def journal(offset:int=Query(0,ge=0)):
    with engine.connect() as c:
        rows=query(c,"SELECT "+COLUMNS+""" FROM lab_runs r JOIN lab_strategies s ON s.id=r.strategy
            ORDER BY r.created DESC LIMIT 50 OFFSET :n""",n=offset)
        return [dict(r) for r in rows.mappings()]


@router.get("/runs/{uid}")
def detail(uid:UUID):
    with engine.connect() as c:
        row=query(c,"SELECT "+COLUMNS+""",r.report,s.config FROM lab_runs r
            JOIN lab_strategies s ON s.id=r.strategy WHERE r.id=:id""",id=uid).mappings().first()
        if not row:
            raise HTTPException(404)
        data=dict(row)
        data["trials"]=query(c,"SELECT detail FROM lab_trials WHERE run=:id ORDER BY trial",id=uid).scalars().all()
        if data["report"]:
            data["report"]=json.loads(zlib.decompress(data["report"]))
        return data


class Decision(Strict):
    decision:Literal["Approve for M6 review","Reject"]


@router.post("/runs/{uid}/review")
def decide(uid:UUID,body:Decision):
    with engine.begin() as c:
        row=query(c,"SELECT * FROM lab_runs WHERE id=:id AND status='complete' FOR UPDATE",id=uid).first()
        if not row:
            raise HTTPException(404)
        if body.decision!="Reject" and (row.options["period"]!="Final" or row.summary["warnings"]
                                       or row.engine!=ENGINE or row.summary["score"] is None):
            raise HTTPException(422,"Approval requires a completed final evaluation without warnings")
        query(c,"INSERT INTO lab_reviews(run,decision) VALUES(:id,:d)",id=uid,d=body.decision)
    return {"decision":body.decision}
