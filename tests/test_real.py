from contextlib import contextmanager
from datetime import date,datetime,timedelta
from decimal import Decimal
import json
import os
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from packages.core.real import store,market,financials,research,automation,recovery,simulation
from packages.core.real.store import query,digest,encode


def prices(n=86):
    today=datetime.now(market.IST).date()
    days=[]
    while len(days)<n:
        today-=timedelta(days=1)
        if today.weekday()<5:
            days.append(today)
    lines=[market.HEADER]
    for i,day in enumerate(reversed(days)):
        for j,s in enumerate(market.UNIVERSE):
            p=100+i+j
            lines.append(f"{day},{s},{p},{p+1},{p-1},{p},500000,1,0,{day}T16:00+05:30")
    return ("\n".join(lines)+"\n").encode()


XML=b"""<xbrl>
<context id="cur"><entity><identifier>Fixture</identifier></entity>
<period><startDate>2023-04-01</startDate><endDate>2024-03-31</endDate></period></context>
<unit id="cash"><measure>iso4217:INR</measure></unit>
<RevenueFromOperations contextRef="cur" unitRef="cash">1250</RevenueFromOperations>
<ProfitLoss contextRef="cur" unitRef="cash">250</ProfitLoss></xbrl>"""
STATEMENT=dict(symbol="INFY",period="2024-03-31",basis="Standalone",frequency="Annual",
               available="2024-05-01T14:00+05:30")
RIGHTS=dict(source="Generated test fixture",storage=True,automation=True)


def test_statement_and_calendar():
    f=financials.extract(XML,**STATEMENT)
    assert f["metrics"]["Net margin"]["value"]=="20.0000"
    with pytest.raises(ValueError):
        financials.extract(b"<!DOCTYPE x>"+XML,**STATEMENT)
    with pytest.raises(ValueError):
        financials.extract(XML,**dict(STATEMENT,frequency="Quarterly"))
    days,issues=market.parse(prices(3))
    assert not issues and not market.validate(days)
    days.pop(sorted(days)[1])
    assert market.validate(days)
    assert market.parse(prices(3).replace(b"500000",b"-1"))[1]
    with pytest.raises(ValueError):
        store.make_db("postgresql://any:p@localhost/demo",False,"")


def test_pdf_and_bank_metrics():
    from fixtures.reports import CASES,make_pdf
    raw=make_pdf(CASES[0])
    report=financials.extract(raw,**STATEMENT)
    assert len(report["facts"])==10 and report["facts"]["revenue"]["page"]==1
    assert all(set(m["refs"])<=report["facts"].keys() for m in report["metrics"].values())
    metrics,issues,_=financials.calculate({k:{"value":v} for k,v in
        dict(grossNpa=10,advances=1000,profit=20,revenue=100).items()},bank=True)
    assert not issues and metrics["Gross NPA"]["value"]=="1.0000" and "Net margin" not in metrics


@pytest.mark.parametrize("format",["range","months_text","months_structured"])
def test_preview_protocol(monkeypatch,format):
    import httpx
    from packages.core.real import nse
    client=httpx.Client
    seen=[]
    day=date(2025,3,28)
    row={"date":day.isoformat(),"symbol":"INFY","close":125}
    def respond(request):
        assert str(request.url)==nse.URL
        msg=json.loads(request.content)
        seen.append(msg["method"])
        if msg["method"]=="notifications/initialized":
            return httpx.Response(202)
        if msg["id"]==1:
            result={"protocolVersion":"2025-06-18"}
        elif msg["id"]==2:
            fields=["symbol","from_date","to_date"] if format=="range" else ["symbol","months","endDate"]
            result=dict(tools=[dict(name="get_stock_history",inputSchema=dict(
                properties={k:{} for k in fields},required=fields))])
        else:
            args=msg["params"]["arguments"]
            if format=="range":
                assert args==dict(symbol="INFY",from_date=day.isoformat(),to_date=day.isoformat())
                result={"content":[{"type":"text","text":"Fixture preview"}]}
            else:
                assert args==dict(symbol="INFY",months=1,endDate=day.isoformat())
                payload=dict(symbol="INFY",summary={"return_pct":50},trading_days=3,
                    data=[dict(row,date="2025-03-27"),row,dict(row,date="2025-03-29")])
                result=({"structuredContent":payload} if format=="months_structured" else
                        {"content":[{"type":"text","text":json.dumps(payload)}]})
        return httpx.Response(200,json={"id":msg["id"],"result":result})
    monkeypatch.setattr(nse.httpx,"Client",lambda **kw:client(transport=httpx.MockTransport(respond),**kw))
    result=nse.lookup("INFY",day,day)
    if format=="range":
        assert result==["Fixture preview"]
    else:
        assert result==dict(symbol="INFY",from_date=day.isoformat(),to_date=day.isoformat(),
                            trading_days=1,data=[row])
    with pytest.raises(ValueError):
        nse.lookup("INFY",day-timedelta(days=90),day)
    assert seen==["initialize","notifications/initialized","tools/list","tools/call"]


def test_nse_month_boundaries_and_invalid_data():
    from packages.core.real import nse
    assert nse.month_count(date(2024,3,1),date(2024,3,31))==1
    assert nse.month_count(date(2024,2,29),date(2024,3,31))==2
    assert nse.month_count(date(2024,11,3),date(2025,1,31))==3
    day=date(2025,3,28)
    for item in ({"symbol":"TCS","date":day.isoformat()},{"symbol":"INFY","date":"invalid"},{}):
        with pytest.raises(ValueError,match="Unexpected NSE"):
            nse.trim_history({"structuredContent":{"symbol":"INFY","data":[item]}},"INFY",day,day)


def test_execution():
    ds,_=market.parse(prices(2))
    day,second=sorted(ds)
    s="INFY"
    bars=ds[second]["bars"]
    old=simulation.initial()
    old["pending"]=[dict(symbol=s,qty=20,reserve=500000,capacity=10,signal=day)]
    filled=simulation.advance(old,[(second,bars)],[])
    assert filled["positions"][s]==10 and filled["events"][0]["partial"]
    assert not simulation.advance(old,[(second,bars)],[],missed=True)["positions"]
    bars[s].update(split="2",dividend=100)
    adj=simulation.advance(filled,[(second,bars)],[])
    assert adj["positions"][s]==20 and adj["cash"]==filled["cash"]+2000
    with pytest.raises(ValueError):
        simulation.verify(filled,dict(adj,cash=0),bars)


@pytest.fixture
def db(monkeypatch,tmp_path):
    if os.getenv("AIQ_DISPOSABLE")!="1":
        pytest.skip("Requires the Windows disposable cluster")
    cfg=store.config()
    assert cfg.local_fixture and not cfg.ready()
    monkeypatch.setenv("AIQUANT_BACKUP_DIR",str(tmp_path))
    cfg.inbox=str(tmp_path)
    monkeypatch.setattr(store,"config",lambda:cfg)
    with store.transaction() as c:
        @contextmanager
        def nested(read=False):
            with c.begin_nested():
                yield c
        monkeypatch.setattr(store,"transaction",nested)
        try:
            yield c
        finally:
            c.rollback()


def test_review_and_recovery(db,tmp_path):
    from apps.api.real import router,status
    assert status()["fixture"]
    from fastapi import FastAPI
    app=FastAPI()
    app.include_router(router(lambda password: password=="fixture"))
    client=TestClient(app)
    response=client.get("/real")
    assert response.is_success,response.text
    assert response.json()["fixture"]
    assert client.post("/real/preview?symbol=INFY&start=2024-01-01&end=2024-01-02").status_code==403
    raw=prices()
    def submit(raw):
        return client.post("/real/import",content=encode(dict(kind="Market",rights=RIGHTS)).encode()+b"\n"+raw)
    bad=submit(raw.replace(b",INFY,",b",UNKNOWN,")).json()["id"]
    def verify(uid,key="fixture"):
        return client.post("/real/do/verify",json=dict(source=uid,password=key))
    assert verify(bad).status_code==422
    uid=submit(raw).json()["id"]
    assert verify(uid,"bad").status_code==403
    assert client.get("/real/prices?symbol=INFY").status_code==422
    assert verify(uid).is_success and submit(raw).status_code==422
    assert len(client.get("/real/prices?symbol=INFY").json()["series"])==86
    results=[]
    for kind in ("Screen","Backtest","Backtest"):
        r=client.post("/real/do/"+kind,json={})
        assert r.is_success,r.text
        results.append(r.json()["id"])
    assert results[-1]==results[-2]
    back=client.get("/real/runs/"+results[-1]).json()
    assert back["strategy"]["matched"] and back["strategy"]["fees"]>0
    assert client.post("/real/do/activate",json=dict(source=uid,password="fixture",
        expected=digest(simulation.STRATEGY))).status_code==422
    path=tmp_path/"file.xml"
    path.write_bytes(XML)
    path.with_suffix(".xml.json").write_text(encode(dict(rights=RIGHTS,statement=STATEMENT)))
    assert automation.scan("Filings").startswith("1") and automation.scan("Filings").startswith("0")
    assert not automation.tick()
    query(db,"UPDATE settings SET auto=true")
    now=datetime.now(market.IST).replace(hour=8,minute=45)
    assert automation.tick(now) and not automation.tick(now)
    name=recovery.backup()
    assert simulation.gates(db)["Recovery"]
    archive=recovery.folder()/name
    assert b"INFY" not in archive.read_bytes()
    archive.write_bytes(b"broken")
    from cryptography.fernet import InvalidToken
    with pytest.raises(InvalidToken):
        recovery.replay(db,archive)


def test_approval_budget_and_replay(db,monkeypatch):
    uid=automation.ingest(db,"Filing",XML,dict(rights=dict(RIGHTS,external=True),statement=STATEMENT))
    market.review(db,uid)
    cfg=store.config()
    cfg.provider="openai"
    with pytest.raises(ValueError):
        research.committee(uid)
    cfg.openai_key=SecretStr("mock")
    cfg.input_rate=1
    cfg.output_rate=5
    cfg.input_bound=8192
    monkeypatch.setattr(store.Config,"ready",lambda _:True)
    query(db,"UPDATE settings SET paid=true,approved=:p",p=research.policy(cfg))
    calls=[]
    def fake(url,**kwargs):
        calls.append(kwargs["json"])
        import httpx
        return httpx.Response(200,request=httpx.Request("POST",url),json=dict(status="completed",
            usage=dict(input_tokens=250,output_tokens=100),output=[dict(type="message",content=[
            dict(type="output_text",text=encode(dict(assessment="Mixed",action="Watch",focus="Profitable",
                 challenge="Limited evidence",citations=["Net margin"])))])]))
    monkeypatch.setattr(research.httpx,"post",fake)
    run=research.committee(uid)
    assert research.committee(uid)==run and len(calls)==3
    assert research.usage(db)["daily"]==Decimal("0.00225")
    assert "Fixture" not in encode(calls)
    cfg.input_rate=500
    query(db,"UPDATE settings SET approved=:p",p=research.policy(cfg))
    with pytest.raises(ValueError,match="allowance"):
        research.reserve(cfg,uid,"Analyst","extra",{},False)
    cfg.input_rate=1
    query(db,"UPDATE settings SET approved=:p",p=research.policy(cfg))
    research.reserve(cfg,uid,"Analyst","unknown",{},False)
    with pytest.raises(ValueError,match="pending"):
        research.reserve(cfg,uid,"Analyst","unknown",{},False)
    assert research.usage(db)["pending"]>0
    snapshot=market.stage(db,prices(),RIGHTS)
    market.review(db,snapshot)
    simulation.analyze(db,"Screen")
    simulation.analyze(db,"Backtest")
    recovery.backup()
    assert all(simulation.gates(db).values())
    simulation.activate(db,snapshot,digest(simulation.STRATEGY))
    assert simulation.settle(db,datetime.now(market.IST)).startswith("0/60")
    assert not simulation.current(db).stopped
    query(db,"UPDATE settings SET auto=true,unattended=true")
    archive=recovery.folder()/recovery.backup()
    # Only the smoke cluster has this temporary owner and this database name.
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    owner=make_url(os.environ["DATABASE_URL"])
    assert owner.host=="127.0.0.1" and owner.port==55433 and owner.database=="quant"
    with create_engine(owner,isolation_level="AUTOCOMMIT").connect() as c:
        c.exec_driver_sql("CREATE DATABASE aq_fixture_restore")
    with create_engine(owner.set(database="aq_fixture_restore")).begin() as restored:
        store.install(restored,True)
        query(restored,"DELETE FROM settings")
        recovery.replay(restored,archive,False)
        assert query(restored,"SELECT NOT(auto OR paid OR unattended) AND last_backup IS NULL FROM settings").scalar()
        assert simulation.current(restored).stopped
        assert research.usage(restored)["pending"]==research.usage(db)["pending"]
        assert market.latest(restored).id==snapshot


def test_free_settings():
    cfg=store.Config(_env_file=None,local_fixture=False,provider="openrouter",
        free_model=store.FREE_MODELS[0],input_bound=12288,openrouter_key=None,
        openai_key=SecretStr("other"),input_rate=8,output_rate=40)
    assert not cfg.ready()
    cfg.openrouter_key=SecretStr("fixture")
    assert cfg.ready()
    cfg.free_model="paid/model"
    assert not cfg.ready()
    cfg.provider="openai"
    assert cfg.ready() and cfg.active_model==cfg.model


def test_free_committee_permissions_replay_and_switch(db,monkeypatch):
    from apps.api.real import router
    from fastapi import FastAPI
    import httpx
    cfg=store.config()
    assert cfg.free and not cfg.ready()
    cfg.openrouter_key=SecretStr("fixture-router")
    cfg.openai_key=SecretStr("fixture-paid")
    cfg.input_bound=12288
    cfg.free_model=store.FREE_MODELS[0]
    app=FastAPI()
    app.include_router(router(lambda password:password=="operator"))
    client=TestClient(app)
    reviewed=automation.ingest(db,"Filing",XML,dict(rights=dict(RIGHTS,openrouter=True),statement=STATEMENT))
    market.review(db,reviewed)
    uid=str(reviewed)
    info=client.get("/real").json()
    assert info["free"] and not info["ready"] and info["rates"]==[0,0,12288]
    assert "fixture-router" not in encode(info)
    args=dict(source=uid,expected=info["policy"],password="operator")
    endpoint="/real/do/committee"
    assert client.post(endpoint,json=args).status_code==422
    monkeypatch.setattr(store.Config,"ready",lambda _:True)
    assert client.post(endpoint,json=dict(args,password="bad")).status_code==403
    for path in ("paid","unattended"):
        assert client.post("/real/do/"+path,json=args).status_code==422
    with pytest.raises(ValueError):
        research.committee(reviewed,True)
    cfg.provider="openai"
    with pytest.raises(ValueError,match="permission"):
        research.committee(reviewed)
    cfg.provider="openrouter"
    calls=[]
    mode="quota"
    def fake(url,**kwargs):
        assert url=="https://openrouter.ai/api/v1/chat/completions"
        assert kwargs["headers"]=={"Authorization":"Bearer fixture-router"}
        body=kwargs["json"]
        calls.append(body)
        assert body["provider"]["max_price"]==dict(request=0,prompt=0,completion=0)
        assert not body["provider"]["allow_fallbacks"] and body["provider"]["require_parameters"]
        assert body["model"]==cfg.free_model and body["model"].endswith(":free")
        assert body["response_format"]["json_schema"]["strict"]
        schema=body["response_format"]["json_schema"]["schema"]["properties"]
        assert schema["citations"]["items"]["enum"]==["Net margin"]
        assert schema["citations"]["minItems"]==1
        assert "Fixture" not in encode(body) and "INFY" not in encode(body)
        request=httpx.Request("POST",url)
        if mode=="quota":
            return httpx.Response(429,request=request)
        answer=encode(dict(assessment="Mixed",action="Watch",focus="Profitability",
            challenge="Insufficient history",citations=["Invented" if mode=="bad" else "Net margin"]))
        return httpx.Response(200,request=request,json=dict(model=cfg.free_model,
            usage=dict(cost=1 if mode=="charge" else 0,prompt_tokens=220,completion_tokens=80),
            choices=[dict(finish_reason="stop",message=dict(content=answer))]))
    monkeypatch.setattr(research.httpx,"post",fake)
    for mode in ("quota","bad","charge"):
        assert client.post(endpoint,json=args).status_code==422
        assert not simulation.gates(db)["Committee"]
    assert len(calls)==3
    mode="ok"
    response=client.post(endpoint,json=args)
    assert response.is_success,response.text
    assert client.post(endpoint,json=args).json()==response.json()
    assert len(calls)==6
    assert [len(json.loads(b["messages"][1]["content"])["prior"]) for b in calls[-3:]]==[0,1,2]
    assert not query(db,"SELECT count(*) FROM calls").scalar()
    summary=client.get("/real").json()
    assert summary["gates"]["Committee"] and not summary["settings"]["paid"]
    assert len(summary["calls"])==6 and not summary["budget"]["daily"]
    assert sum(r["status"]=="Complete" for r in summary["calls"])==3
    cfg.free_model=store.FREE_MODELS[1]
    assert not simulation.gates(db)["Committee"]
    assert client.post(endpoint,json=args).status_code==422
    response2=client.post(endpoint,json=dict(args,expected=research.policy(cfg)))
    assert response2.is_success and response2.json()!=response.json() and len(calls)==9


def test_one_time_free_permission(db,monkeypatch):
    from apps.api.real import router
    from fastapi import FastAPI
    from packages.core.real import free_review
    cfg=store.config()
    app=FastAPI()
    app.include_router(router(lambda password:password=="operator"))
    client=TestClient(app)
    uid=automation.ingest(db,"Filing",XML,dict(rights=RIGHTS,statement=STATEMENT))
    endpoint="/real/do/committee"
    args=dict(source=str(uid),expected=research.policy(cfg),password="operator",
              one_time_openrouter_digest=digest(XML))
    calls=[]
    def fake(*a):
        calls.append(a[2])
        return dict(assessment="Mixed",action="Abstain",focus="Cash",challenge="History",citations=["Net margin"])
    monkeypatch.setattr(free_review,"invoke",fake)
    assert client.post(endpoint,json=args).status_code==422
    market.review(db,uid)
    assert client.post(endpoint,json=dict(args,password="bad")).status_code==403
    assert client.post(endpoint,json=dict(args,one_time_openrouter_digest="wrong")).status_code==422
    assert not calls
    assert client.post(endpoint,json=args).is_success and len(calls)==3
    assert client.post(endpoint,json=dict(args,one_time_openrouter_digest=None)).status_code==422
    assert not query(db,"SELECT rights FROM imports WHERE id=:uid",uid=uid).scalar()["openrouter"]
    assert query(db,"SELECT count(*) FROM audit WHERE event='One-time OpenRouter permission'").scalar()==1
