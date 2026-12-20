"""Authenticated M4 research only. All data is local and synthetic."""
from datetime import date,datetime,time
import json
import zlib
from uuid import UUID
from fastapi import APIRouter,Header,HTTPException,Query
from pydantic import BaseModel,Field,ConfigDict

from fixtures.universe import START,SYMBOLS
from packages.core.db import engine,query
from packages.core.market import IST
from packages.core.screen import Profile,GROUPS,screen
from packages.core.screen_jobs import (STAGES,digest,encode,enqueue_screen,latest,profile_by_id)

router = APIRouter(prefix="/screener")


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: int = Field(gt=0)
    day: date | None = None
    symbol: str | None = None


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: int = Field(gt=0)
    enabled: bool
    at_time: time


@router.get("")
def workspace():
    with engine.connect() as c:
        profiles = query(c,"SELECT * FROM screen_profiles ORDER BY id DESC")
        items = [dict(id=p.id,version=p.version,**Profile.model_validate(p.settings).model_dump())
                 for p in profiles]
        schedule = query(c,"SELECT * FROM screen_schedule").mappings().one()
        return dict(profiles=items,schedule=dict(schedule),latest=latest(datetime.now(IST)),
                    start=START,stages=STAGES,groups=[list(g) for g in GROUPS])


@router.post("/profiles")
def save_profile(body:Profile):
    with engine.begin() as c:
        query(c,"SELECT pg_advisory_xact_lock(70404)")
        uid = query(c,"""INSERT INTO screen_profiles(name,version,settings)
            SELECT :n,COALESCE(max(version),0)+1,:settings FROM screen_profiles WHERE name=:n
            RETURNING id""",n=body.name,settings=encode(body.model_dump())).scalar_one()
        return {"id":uid}


@router.post("/schedule")
def schedule(body:Schedule):
    at = body.at_time
    if at.tzinfo or at.second or at.microsecond or not time(15,30)<=at<=time(23,39):
        raise HTTPException(422,"Select a start between 15:30 and 23:39 IST")
    with engine.begin() as c:
        try:
            profile_by_id(c,body.profile)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        query(c,"""UPDATE screen_schedule SET profile=:p,at_time=:t,enabled=:enabled,
              last_session=CASE WHEN NOT enabled AND :enabled THEN NULL ELSE last_session END""",
              p=body.profile,t=at,enabled=body.enabled)
    return {"ok":True}


@router.post("/runs",status_code=202)
def submit(body:Request,idempotency_key:UUID=Header()):
    current = latest(datetime.now(IST))
    day = body.day or current
    if day<START or day>current or day.weekday()>=5:
        raise HTTPException(422,"Use a completed synthetic weekday session")
    if body.symbol is not None and body.symbol not in SYMBOLS:
        raise HTTPException(422,"Unknown simulated instrument")
    with engine.begin() as c:
        try:
            uid = enqueue_screen(c,str(idempotency_key),day,
                                 "reconstruction" if body.day else "manual",body.profile,body.symbol)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        return {"id":uid}


@router.get("/runs")
def journal(offset:int=Query(0,ge=0)):
    with engine.connect() as c:
        runs = query(c,"""SELECT id,created,status,session_day,mode,profile,stage,symbol,error,
            result->'decisions' AS decisions FROM screen_runs
            ORDER BY created DESC,id LIMIT 30 OFFSET :offset""",offset=offset)
        return [dict(row) for row in runs.mappings()]


@router.get("/runs/{uid}")
def replay(uid:UUID):
    with engine.connect() as c:
        row = query(c,"SELECT * FROM screen_runs WHERE id=:id",id=uid).mappings().first()
        if not row:
            raise HTTPException(404)
        return dict(row)


@router.get("/runs/{uid}/compare")
def compare(uid:UUID,profile:int):
    with engine.connect() as c:
        row = query(c,"""SELECT r.session_day,r.source,s.raw_data FROM screen_runs r
            JOIN snapshots s ON s.hash=r.source WHERE r.id=:id AND r.status='complete'""",id=uid).first()
        if not row:
            raise HTTPException(404)
        try:
            cfg = profile_by_id(c,profile)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
    raw = bytes(row.raw_data)
    if digest(raw)!=row.source:
        raise HTTPException(409,"Snapshot checksum mismatch")
    rows = screen(json.loads(zlib.decompress(raw)),str(row.session_day),cfg)
    return {r["symbol"]:dict(rank=r["rank"],score=r["score"]) for r in rows}
