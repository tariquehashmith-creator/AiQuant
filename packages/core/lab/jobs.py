"""Local experiment persistence. PostgreSQL locks protect claims across worker exits."""
import hashlib
import json
import logging
import math
import time
import zlib
from uuid import uuid4
from typing import Literal
from pydantic import Field,model_validator
from packages.core.db import engine,query
from .schema import Strategy,Strict,METHODS,SCENARIOS

ENGINE="lab-v1"


def clean(x):
    if isinstance(x,dict):
        return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):
        return [clean(v) for v in x]
    if hasattr(x,"item"):
        return clean(x.item())
    if isinstance(x,float) and not math.isfinite(x):
        return None
    return x


def encode(value):
    return json.dumps(clean(value),sort_keys=True,separators=(",",":"),allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


class RunOptions(Strict):
    strategy:int=Field(gt=0)
    period:Literal["Development","Walk-forward","Final"]="Development"
    scenario:str="Standard"
    robust:bool=False
    seed:int=Field(17,ge=0,le=2147483647)
    paths:int=Field(1000,ge=100,le=3000)
    method:str=""
    count:int=Field(10,ge=1,le=50)
    confirm_final:bool=False

    @model_validator(mode="after")
    def check(self):
        if self.scenario not in SCENARIOS or (self.method and self.method not in METHODS):
            raise ValueError("Unsupported simulation or research method")
        if self.method and (self.period!="Development" or self.scenario!="Standard" or self.robust):
            raise ValueError("Search uses development data and standard costs only")
        if self.period=="Final" and (not self.confirm_final or self.scenario!="Standard" or not self.robust):
            raise ValueError("Final requires explicit confirmation, full validation and standard costs")
        return self


def save(c,cfg):
    query(c,"SELECT pg_advisory_xact_lock(70505)")
    data=cfg.model_dump()
    key=fingerprint(data)
    current=query(c,"SELECT id FROM lab_strategies WHERE name=:name AND fingerprint=:f",
                  name=cfg.name,f=key).scalar()
    if current:
        return current
    return query(c,"""INSERT INTO lab_strategies(name,version,config,fingerprint)
        SELECT :name,COALESCE(max(version),0)+1,:cfg,:f FROM lab_strategies WHERE name=:name
        RETURNING id""",name=cfg.name,cfg=encode(data),f=key).scalar_one()


def submit(c,body):
    query(c,"SELECT pg_advisory_xact_lock(70506)")
    cfg=query(c,"SELECT fingerprint FROM lab_strategies WHERE id=:s",s=body.strategy).scalar()
    if not cfg:
        raise ValueError("Unknown strategy version")
    options=body.model_dump()
    if body.method:
        options["paths"]=1000
    else:
        options["count"]=0
    key=fingerprint([ENGINE,cfg,options])
    prior=query(c,"SELECT id FROM lab_runs WHERE fingerprint=:k",k=key).scalar()
    if prior:
        return prior
    if body.period=="Final":
        previous=query(c,"""SELECT id FROM lab_runs WHERE strategy=:s AND options->>'period'='Final'""",
                       s=body.strategy).scalar()
        if previous:
            raise ValueError("Final already frozen for this version. Replay the original.")
        validation=query(c,"""SELECT id,summary FROM lab_runs WHERE strategy=:s AND engine=:e
            AND status='complete' AND options->>'period'='Walk-forward'
            AND options->>'scenario'='Standard' AND options->>'robust'='true'
            ORDER BY completed DESC LIMIT 1""",s=body.strategy,e=ENGINE).first()
        if not validation or validation.summary["warnings"]:
            raise ValueError("Complete a standard walk-forward robustness run without warnings first")
        options["validation_id"]=str(validation.id)
    return query(c,"""INSERT INTO lab_runs(id,strategy,fingerprint,engine,options)
        VALUES(:id,:s,:k,:e,:o) RETURNING id""",
        id=uuid4(),s=body.strategy,k=key,e=ENGINE,o=encode(options)).scalar_one()


def compute(job):
    from .analytics import run_report,score
    cfg=Strategy.model_validate(job.config)
    opt=job.options
    if job.engine!=ENGINE:
        raise ValueError("Engine changed")
    if opt["method"]:
        from .research import experiments
        def prepare(item):
            with engine.begin() as c:
                query(c,"""INSERT INTO lab_trials VALUES(:uid,:n,:data)
                     ON CONFLICT(run,trial) DO NOTHING""",uid=job.id,n=item["index"],data=encode(item))
                return query(c,"SELECT detail FROM lab_trials WHERE run=:uid AND trial=:n",
                             uid=job.id,n=item["index"]).scalar_one()
        def persist(item):
            with engine.begin() as c:
                query(c,"""UPDATE lab_trials SET detail=:data WHERE run=:uid AND trial=:n
                      AND detail->>'status'='running' RETURNING trial""",
                      uid=job.id,n=item["index"],data=encode(item)).scalar_one()
        result=experiments(cfg,opt["method"],opt["count"],opt["seed"],persist,prepare)
        if not result["successful"]:
            raise ValueError("All trials failed")
        return result,result
    if opt["period"]=="Final":
        with engine.connect() as c:
            data=query(c,"""SELECT report FROM lab_runs WHERE id=:id AND strategy=:s
                AND engine=:e AND status='complete' AND options->>'period'='Walk-forward'
                AND options->>'scenario'='Standard' AND options->>'robust'='true'""",
                id=opt["validation_id"],s=job.strategy,e=ENGINE).scalar_one()
        validation=json.loads(zlib.decompress(data))
        if validation["warnings"] or len(validation["folds"])!=3:
            raise ValueError("Incomplete validation")
    result=run_report(cfg,opt["period"],opt["scenario"],opt["seed"],opt["paths"],opt["robust"])
    if opt["period"]=="Final":
        result["folds"]=validation["folds"]
        result["components"],result["score"]=score(cfg,result["stats"],result["folds"],result["stress"])
    return {k:result[k] for k in ("score","stats","warnings","checksum","start","end")},result


def process_lab():
    # Hold transaction-scoped locks, not row locks, while trial checkpoints commit.
    with engine.begin() as lock:
        if not any(query(lock,"SELECT pg_try_advisory_xact_lock(:n)",n=n).scalar()
                   for n in (70510,70511)):
            return False
        candidates=query(lock,"""SELECT id FROM lab_runs WHERE status IN ('queued','running')
            ORDER BY created LIMIT 3""").scalars().all()
        for uid in candidates:
            if not query(lock,"SELECT pg_try_advisory_xact_lock(hashtextextended(:key,5))",key=str(uid)).scalar():
                continue
            with engine.begin() as c:
                job=query(c,"""SELECT r.*,s.config FROM lab_runs r JOIN lab_strategies s
                    ON s.id=r.strategy WHERE r.id=:id AND r.status IN ('queued','running')""",id=uid).first()
                if not job:
                    continue
                query(c,"UPDATE lab_runs SET status='running',attempts=attempts+1 WHERE id=:id",id=uid)
            try:
                if job.attempts>=3:
                    raise RuntimeError("Repeated worker interruption")
                summary,report=compute(job)
                raw=zlib.compress(encode(report).encode())
                with engine.begin() as c:
                    query(c,"""UPDATE lab_runs SET status='complete',completed=clock_timestamp(),
                        summary=:s,report=:data WHERE id=:id""",id=uid,s=encode(summary),data=raw)
            except Exception as exc:
                logging.warning("Lab run %s failed (%s)",uid,type(exc).__name__)
                with engine.begin() as c:
                    query(c,"""UPDATE lab_runs SET status='failed',error=:msg,
                        completed=clock_timestamp() WHERE id=:id""",id=uid,msg=type(exc).__name__)
            return True
    return False


def lab_loop():
    while True:
        try:
            if not process_lab():
                time.sleep(2)
        except Exception as exc:
            logging.warning("Lab queue unavailable (%s)",type(exc).__name__)
            time.sleep(5)
