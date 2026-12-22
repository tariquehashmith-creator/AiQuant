"""Local authenticated controls for a separate real-data workspace."""
from datetime import datetime,date
from typing import Literal
from uuid import UUID
import json
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, SecretStr, ValidationError
from starlette.concurrency import run_in_threadpool
from packages.core.real import store,market,financials,simulation,research,nse,automation,recovery
from packages.core.real.store import query,audit


class SafeRoute(APIRoute):
    def get_route_handler(self):
        handle=super().get_route_handler()
        async def wrapped(request):
            try:
                return await handle(request)
            except HTTPException:
                raise
            except (ValidationError,UnicodeError,json.JSONDecodeError,KeyError,TypeError,ArithmeticError):
                raise HTTPException(422,"Check file format, metadata, units and permissions") from None
            except ValueError as e:
                if e.__traceback__:
                    import traceback
                    if "/core/real/" in traceback.extract_tb(e.__traceback__)[-1].filename.replace("\\","/"):
                        raise HTTPException(422,str(e)[:200]) from None
                raise HTTPException(422,"Check settings, dates and input format") from None
            except Exception:
                raise HTTPException(503,"Operation unavailable. Check database, migration and provider status.") from None
        return wrapped


class Command(BaseModel):
    password: SecretStr|None=None
    source: UUID|None=None
    expected: str=""
    one_time_openrouter_digest: str|None=None
    cutoff: date|None=None


def status():
    cfg=store.config()
    result=dict(connected=False,fixture=cfg.local_fixture,universe=market.UNIVERSE,header=market.HEADER,
        fields=list(financials.TAGS)+list(financials.EXTRA),units=list(financials.UNITS),
        model=cfg.active_model,provider=cfg.provider,free=cfg.free,ready=cfg.ready(),
        rates=[0,0,cfg.input_bound] if cfg.free else [cfg.input_rate,cfg.output_rate,cfg.input_bound],
        policy=research.policy(cfg),strategy=simulation.STRATEGY,mandate=store.digest(simulation.STRATEGY),
        schedule=automation.PLAN,nse=cfg.nse_enabled and not cfg.local_fixture,inbox=bool(cfg.inbox))
    if not cfg.real_url:
        return result
    with store.transaction(True) as c:
        def rows(sql):
            return [dict(r) for r in query(c,sql).mappings()]
        data=market.latest(c)
        b=simulation.current(c)
        settings=rows("SELECT * FROM settings")[0]
        settings["paid"]=bool(not cfg.free and settings["paid"] and settings["approved"]==result["policy"] and cfg.ready())
        settings["unattended"]=bool(settings["paid"] and settings["unattended"])
        result.update(connected=True,settings=settings,budget=research.usage(c),gates=simulation.gates(c),
            imports=rows("""SELECT id,kind,digest,rights,created,reviewed,payload->'issues' issues,
                payload->>'symbol' symbol,payload->>'period' period,payload->>'basis' basis,
                payload->>'frequency' frequency,payload->>'coverage' coverage
                FROM imports ORDER BY created DESC LIMIT 500"""),
            runs=rows("""SELECT id,kind,source,created,fingerprint,result->>'day' AS day,
                result->>'symbol' symbol,result->>'period' period,result->>'final' decision
                FROM runs ORDER BY created DESC LIMIT 250"""),
            calls=rows("""SELECT id,role,model,source,reserved,charged,usage,status,created,elapsed
                FROM calls UNION ALL SELECT id,details->>'role',details->>'model',
                (details->>'source')::uuid,0,0,details->'usage',details->>'status',
                created,(details->>'elapsed')::int FROM audit WHERE event='Free result'
                ORDER BY created DESC LIMIT 100"""),
            audit=rows("SELECT * FROM audit ORDER BY created DESC LIMIT 100"),
            jobs=rows("SELECT * FROM jobs ORDER BY created DESC LIMIT 60"),
            latest=dict(id=data.id,day=market.sessions(data)[-1][0],count=data.payload["coverage"]) if data else None,
            book=dict(b._mapping) if b else None,
            sessions=rows("SELECT * FROM sessions ORDER BY day DESC") if b else [])
    return result


def upload(raw):
    header,content=raw.split(b"\n",1)
    if len(header)>32000:
        raise ValueError("Metadata exceeds limit")
    meta=json.loads(header)
    with store.transaction() as c:
        return {"id":automation.ingest(c,meta["kind"],content,meta)}


def router(authenticate):
    api=APIRouter(prefix="/real",route_class=SafeRoute)
    api.get("")(status)

    @api.post("/import")
    async def submit(request:Request):
        return await run_in_threadpool(upload,await request.body())

    @api.get("/items/{uid}")
    def item(uid:UUID,download:bool=False):
        with store.transaction(True) as c:
            r=query(c,"""SELECT kind,digest,rights,reviewed,payload,
                CASE WHEN :download THEN raw END AS raw FROM imports WHERE id=:id""",
                id=uid,download=download).first()
            if not r:
                raise HTTPException(404)
            if download:
                ext="csv" if r.kind=="Market" else ("pdf" if r.payload["format"]=="PDF" else "xml")
                return Response(bytes(r.raw),media_type="application/octet-stream",
                    headers={"Content-Disposition":f'attachment; filename="{r.digest}.{ext}"'})
            p=dict(r.payload)
            if r.kind=="Market":
                days=p.pop("days")
                if days:
                    p.update(first=min(days),last=max(days))
            return dict(id=uid,kind=r.kind,digest=r.digest,rights=r.rights,reviewed=r.reviewed,**p)

    @api.get("/runs/{uid}")
    def run(uid:UUID):
        with store.transaction(True) as c:
            r=query(c,"SELECT * FROM runs WHERE id=:id",id=uid).first()
            if not r:
                raise HTTPException(404)
            return dict(id=uid,kind=r.kind,sourceId=r.source,fingerprint=r.fingerprint,**r.result)

    @api.get("/prices")
    def prices(symbol:str,cutoff:date|None=None):
        with store.transaction(True) as c:
            data=market.latest(c)
            if not data or symbol not in market.UNIVERSE:
                raise ValueError("Choose a stock after verifying prices")
            series=market.series(market.sessions(data,cutoff),symbol)
            if not series:
                raise ValueError("No prices at cutoff")
            return dict(id=data.id,symbol=symbol,series=series)

    @api.post("/preview")
    def preview(symbol:str,start:date,end:date):
        cfg=store.config()
        if cfg.local_fixture or not cfg.nse_enabled:
            raise HTTPException(403,"NSE preview disabled")
        return {"preview":nse.lookup(symbol,start,end)}

    @api.post("/do/{action}")
    def execute(action:Literal["verify","Screen","Backtest","committee","paid","unattended","disable",
            "auto","pause","activate","stop","release","settle","backup","scan"],body:Command):
        cfg=store.config()
        now=datetime.now(market.IST)
        if action in ("verify","paid","unattended","auto","activate","release","committee"):
            if not body.password or not authenticate(body.password.get_secret_value()):
                raise HTTPException(403,"Operator confirmation failed")
        if action=="committee":
            if body.expected!=research.policy(cfg):
                raise ValueError("Review current pricing first")
            return {"id":research.committee(body.source,expected=body.expected,
                    one_time_openrouter_digest=body.one_time_openrouter_digest)}
        if action=="backup":
            return {"message":recovery.backup()}
        if action=="scan":
            return {"message":" · ".join(automation.scan(k) for k in ("Filings","Market"))}
        with store.transaction() as c:
            if action=="verify":
                market.review(c,body.source)
            elif action in ("Screen","Backtest"):
                return {"id":simulation.analyze(c,action,body.cutoff)["id"]}
            elif action=="activate":
                simulation.activate(c,body.source,body.expected)
            elif action=="settle":
                return {"message":simulation.settle(c,now)}
            elif action in ("release","stop"):
                b=simulation.current(c,True)
                if not b or b.stopped or b.id!=body.source:
                    raise ValueError("No matching active account")
                if action=="release":
                    last=simulation.last(c,b)
                    if not b.risk or str(last.day)!=body.expected:
                        raise ValueError("Review latest session risk")
                    query(c,"UPDATE books SET reviewed=:d,risk=false WHERE id=:id",id=b.id,d=last.day)
                else:
                    query(c,"UPDATE books SET stopped=true WHERE id=:id",id=b.id)
            elif action=="disable":
                query(c,"UPDATE settings SET paid=false,approved=NULL,unattended=false")
            elif action=="pause":
                query(c,"UPDATE settings SET auto=false,unattended=false")
            elif action=="auto":
                query(c,"UPDATE settings SET auto=true")
            elif action in ("paid","unattended"):
                settings=query(c,"SELECT * FROM settings FOR UPDATE").one()
                if cfg.free:
                    raise ValueError("Paid and unattended calls are disabled in free mode")
                if body.expected!=research.policy(cfg) or not cfg.ready():
                    raise ValueError("Check model access, pricing and input ceiling")
                if action=="paid":
                    query(c,"UPDATE settings SET paid=true,unattended=false,approved=:p",p=body.expected)
                else:
                    if not (settings.auto and settings.paid and settings.approved==body.expected and
                            simulation.gates(c)["Committee"]):
                        raise ValueError("Enable automation and complete a manual committee first")
                    query(c,"UPDATE settings SET unattended=true")
            audit(c,action,source=body.source,expected=body.expected)
            return {"message":"Saved"}
    return api
