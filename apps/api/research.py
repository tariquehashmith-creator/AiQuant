from datetime import datetime, timezone
from functools import lru_cache
from decimal import Decimal
import json
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from fixtures.reports import CASES, make_pdf
from packages.core.analyst import Gateway, generate, observations
from packages.core.db import engine, query
from packages.core.market import IST, coverage
from packages.core.reports import parse_pdf, save

router=APIRouter(prefix="/research")


class Upload(BaseModel):
    instrument: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_.&-]{0,63}$")
    available_at: datetime
    rights: str = Field(min_length=1,max_length=300)
    storage_permitted: bool
    external_ok: bool=False


def report(c,uid):
    row=query(c,"SELECT * FROM reports WHERE id=:id",id=uid).mappings().first()
    if not row:
        raise HTTPException(404)
    return row


@lru_cache(maxsize=1)
def examples():
    samples=[]
    expected=json.loads(Path("fixtures/expected-inr.json").read_text(),parse_float=Decimal)
    for case,labels in zip(CASES,expected,strict=True):
        raw=make_pdf(case)
        parsed=parse_pdf(raw)
        if parsed["issues"] or [Decimal(f["inr"]) for f in parsed["facts"].values()]!=labels:
            raise HTTPException(422,"Fixture extraction failed")
        info=dict(instrument=case[0],available_at=datetime.fromisoformat(case[1]+"T18:00:00+05:30"),
                  rights="Synthetic local example",external_ok=False)
        samples.append((raw,info,parsed))
    return samples


@router.post("/sample")
def sample():
    with engine.begin() as c:
        return [save(c,*args,synthetic=True) for args in examples()]


@router.post("/upload")
async def upload(request:Request,instrument:str,available_at:datetime,rights:str,storage_permitted:bool,
                 external_ok:bool=False):
    try:
        info=Upload(instrument=instrument,available_at=available_at,rights=rights.strip(),
                    storage_permitted=storage_permitted,external_ok=external_ok)
    except ValueError as exc:
        raise HTTPException(422,"Check the instrument and rights fields") from exc
    if not info.storage_permitted:
        raise HTTPException(403,"Local storage permission required")
    if available_at.tzinfo is None or available_at>datetime.now(timezone.utc):
        raise HTTPException(422,"Choose a past public timestamp with timezone")
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>8000000:
            raise HTTPException(413,"Maximum PDF size is 8 MB")
        raw.extend(chunk)
    try:
        parsed=await run_in_threadpool(parse_pdf,bytes(raw))
        if parsed.get("instrument",instrument)!=instrument:
            parsed["issues"].append("Instrument mismatch")
        if parsed.get("period","")>available_at.astimezone(IST).date().isoformat():
            parsed["issues"].append("Fiscal period ends after publication")
        with engine.begin() as c:
            return {"id":save(c,bytes(raw),info.model_dump(),parsed)}
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


@router.get("")
def history(cutoff:datetime|None=None,historical:bool=False):
    if cutoff and cutoff.tzinfo is None:
        raise HTTPException(422,"Include a timezone")
    with engine.connect() as c:
        rows=query(c,"""SELECT id,instrument,available_at,ingested_at,synthetic,
            extraction->>'period' AS period,extraction->>'basis' AS basis
            FROM reports WHERE available_at<=:cut AND (:historical OR ingested_at<=:cut)
            ORDER BY instrument,available_at DESC,ingested_at DESC""",
            cut=cutoff or datetime.now(timezone.utc),historical=historical)
        return [dict(r) for r in rows.mappings()]


@router.get("/{uid}")
def detail(uid:UUID, snapshot:UUID|None=None, cutoff:datetime|None=None,historical:bool=False):
    cut=cutoff or datetime.now(timezone.utc)
    if cut.tzinfo is None:
        raise HTTPException(422,"Include a timezone")
    with engine.connect() as c:
        row=report(c,uid)
        if row["available_at"]>cut or (not historical and row["ingested_at"]>cut):
            raise HTTPException(422,"Report outside cutoff")
        allowed=row["reviewed_at"] and (historical or row["reviewed_at"]<=cut)
        notes=query(c,"""SELECT id,created,status,model,response,charged,reserved FROM research_notes
            WHERE report=:r AND created<=:cut ORDER BY created DESC LIMIT 10""",r=uid,cut=cut)
        prices=[]
        if snapshot:
            try:
                dataset=coverage(c,snapshot,cut,historical)
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
            if not dataset:
                raise HTTPException(404)
            prices=[r for r in dataset["cells"] if r["id"]==row["instrument"]][-5:]
        return dict(row, cards=observations(row["extraction"]) if allowed else {},
                    notes=[dict(n) for n in notes.mappings()],prices=prices,
                    enabled=bool(row["external_ok"] and Gateway().ready()))


@router.get("/{uid}/pages/{page}")
def source(uid:UUID,page:int):
    with engine.connect() as c:
        row=report(c,uid)
        if not 1<=page<=row["extraction"]["pages"]:
            raise HTTPException(404)
        raw=query(c,"SELECT raw_data FROM snapshots WHERE hash=:h",h=row["source"]).scalar_one()
    try:
        return Response(parse_pdf(bytes(raw),page),media_type="image/png")
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


@router.post("/{uid}/review")
def approve(uid:UUID):
    with engine.begin() as c:
        row=report(c,uid)
        if row["extraction"]["issues"]:
            raise HTTPException(422,"Resolve extraction issues before review")
        query(c,"UPDATE reports SET reviewed_at=clock_timestamp() WHERE id=:id AND reviewed_at IS NULL",id=uid)
    return {"ok":True}


@router.post("/{uid}/note")
def note(uid:UUID,remote:bool=False):
    if remote:
        from packages.core.real.store import config
        if config().real_url:
            raise HTTPException(403,"External research is managed in the real workspace")
    with engine.connect() as c:
        row=report(c,uid)
    try:
        return {"id":generate(row,remote)}
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
