from copy import deepcopy
import numpy as np
import pytest
from pydantic import ValidationError
from packages.core.lab.schema import Strategy,Fees,templates,Group,Rule
from packages.core.lab.market import load_market,YEAR,DEV
from packages.core.lab.ledger import Ledger,Order,charges
from packages.core.lab.simulation import simulate,conditions
from test_m1 import isolated


def test_cash_to_paise_and_duplicate():
    cfg = templates()[0]
    cfg.fees = Fees(brokerage=10,cap=0,buy_tax=0,sell_tax=0,stamp=0,exchange=0,regulator=0,
                    depository=0,gst=0,slippage=0,spread=0,dynamic=False,participation=100)
    ledger = Ledger(cfg,"Standard",["Fri","Mon","Tue","Wed"])
    order = Order(0,10,"Rank",0)
    ledger.fill(1,order,10005,100,0)
    ledger.fill(1,order,10005,100,0)
    assert ledger.cash==100000000-100050-100 and ledger.book[0].qty==10
    ledger.adjust(2,0,2,125)
    assert ledger.book[0].qty==20
    ledger.fill(3,Order(0,-20,"Exit",2),5500,100,0)
    assert not ledger.book and ledger.cash==100012240 and ledger.trades==[(12240,2)]
    assert ledger.costs["Brokerage"]==210
    assert sum(charges(100050,True,cfg.fees,2).values())==200


def test_order_constraints():
    cfg=templates()[0]
    ledger=Ledger(cfg,"Zero",["a","b","c"])
    ledger.fill(1,Order(0,20,"Entry",0),1234,500,0,5000)
    assert ledger.book[0].qty==4 and ledger.log[-1]["status"]=="Partial"
    ledger.fill(1,Order(1,2,"Entry",0),0,500,0)
    assert ledger.log[-1]["status"]=="Expired"
    ledger.fill(2,Order(1,2,"Entry",1),1234,0,0)
    assert ledger.log[-1]["status"]=="Rejected"
    ledger.fill(2,Order(2,20,"Entry",1),ledger.cash+1,500,0)
    assert ledger.log[-1]["status"]=="Rejected"
    with pytest.raises(ValueError):
        ledger.fill(1,Order(3,2,"Future",1),1234,500,0)


def test_safe_schema():
    base=templates()[0].model_dump()
    for override in [dict(entry={"rules":[{"feature":"open('x')","op":">","value":3}]}),
                     dict(code="print('test')"),dict(issuer=-1),dict(allocation="Risk per trade"),
                     dict(allocation="Custom",custom={"LAB01":101})]:
        with pytest.raises(ValidationError):
            Strategy.model_validate({**base,**override})
    d=dict(eligible=np.ones((3,50),bool),Close=np.repeat([[1],[3],[2]],50,axis=1))
    rules=Group(rules=[Group(join="OR",rules=[Rule(feature="Close",op="crosses above",value=2)])])
    assert conditions(rules,d,False)[:,0].tolist()==[False,True,False]


def test_no_lookahead_and_first_open():
    from datetime import date
    from packages.core.lab.market import features
    market=load_market(DEV)
    strategy=templates()[0]
    a=simulate(market,strategy,YEAR,YEAR+40,"Zero")
    first=a.ledger.log[0]
    i=int(first["symbol"][3:])-1
    signal=market.days.index(first["signal"])
    assert date.fromisoformat(first["signal"]).weekday()==4
    eligible=np.flatnonzero(market.data["eligible"][signal])
    expected=sorted(eligible,key=lambda j:(-market.data["Return60"][signal,j],j))
    assert i==expected[0]
    assert first["day"]==market.days[signal+1]
    assert first["price"]==round(market.data["opening"][signal+1,i]*100)
    assert all(r["holdings"]<=10 and r["cash"]>=0 for r in a.curve)
    b=deepcopy(market)
    for k in ("opening","low","high","close"):
        b.data[k][YEAR+30:] *= 1.5
    b.data["profit"][YEAR+30:] *= 2
    b.data=features(b.data)
    for key in ("Return60","M4 score","M4 rank","Committee"):
        np.testing.assert_allclose(market.data[key][:YEAR+30],b.data[key][:YEAR+30],equal_nan=True)
    altered=simulate(b,strategy,YEAR,YEAR+40,"Zero")
    assert a.curve[:30]==altered.curve[:30]
    assert [o for o in a.ledger.log if o["day"]<market.days[YEAR+30]]==[
        o for o in altered.ledger.log if o["day"]<market.days[YEAR+30]]


def test_allocations_and_limits():
    market=load_market(DEV)
    from packages.core.lab.schema import SIZING
    for method in SIZING:
        cfg=templates()[0].model_copy(update=dict(allocation=method,stop=8,custom={"LAB01":5}))
        result=simulate(market,cfg,YEAR,YEAR+40)
        assert result.curve and min(r["cash"] for r in result.curve)>=0
    cfg=templates()[0].model_copy(update=dict(order="Limit",limit_pct=49))
    run=simulate(market,cfg,YEAR,YEAR+40)
    assert any(t["status"]=="Expired" for t in run.ledger.log)
    assert not run.ledger.trades


def test_seeded_resampling_and_holdout():
    from packages.core.lab.analytics import monte_carlo
    from packages.core.lab.jobs import RunOptions
    r=np.linspace(-.03,.04,100)
    assert monte_carlo(r,22,100)==monte_carlo(r,22,100)
    for values in (dict(count=51),dict(method="Random",period="Walk-forward"),
                   dict(method="Grid",period="Final",confirm_final=True),dict(period="Final")):
        with pytest.raises(ValidationError):
            RunOptions(strategy=1,**values)


def test_reconciliation_and_stop_priority():
    from packages.core.lab.ledger import Lot
    market=load_market(DEV)
    cfg=templates()[0].model_copy(update=dict(stop=10,target=10))
    run=simulate(market,cfg,YEAR,YEAR+40)
    lot=Lot(10,100000,0,10000)
    assert run.bracket(0,YEAR,lot,8200,8000,11200,1)==(8200,"Stop loss")
    assert run.bracket(0,YEAR,lot,10000,8000,11200,1)==(9000,"Stop loss")
    run.ledger.log[0]["cash"]+=1
    with pytest.raises(ArithmeticError):
        run.reconcile()


@pytest.mark.parametrize("method",["Grid","Random","Bayesian","Genetic"])
def test_trial_resume_preserves_proposals(method,monkeypatch):
    from types import SimpleNamespace
    from packages.core.lab import research
    checkpoint={}
    calls=[]
    def prepare(item):
        return checkpoint.setdefault(item["index"],deepcopy(item))
    def evaluate(draft):
        number=len(calls)+1
        saved=checkpoint[number]
        assert saved["status"]=="running" and saved["params"]==draft["params"]
        calls.append(saved["params"])
        return dict(stats={"Sharpe":number/10,"Drawdown %":5,"Trades":50},
                    question=saved["hypothesis"],evaluation="fixture")
    def settle(item):
        checkpoint[item["index"]]=deepcopy(item)
    monkeypatch.setattr(research,"FLOW",SimpleNamespace(invoke=evaluate))
    monkeypatch.setattr(research,"load_market",lambda end:SimpleNamespace(checksum="sample"))
    args=(templates()[0],method,6,17,settle,prepare)
    result=research.experiments(*args)
    assert result["successful"]==6
    assert research.experiments(*args)==result
    assert len(calls)==6


def test_walk_forward_and_stress_use_only_validation(monkeypatch):
    from packages.core.lab import analytics
    from packages.core.lab.market import VALID
    def validation(end):
        assert end==VALID
        return load_market(end)
    monkeypatch.setattr(analytics,"load_market",validation)
    report=analytics.run_report(templates()[0],"Walk-forward","Standard",17,1000,True)
    assert [x["year"] for x in report["folds"]]==["2021","2022","2023"]
    assert len(report["stress"])==7 and len(report["sensitivity"])==9
    assert set(report["scenarios"])=={"Standard","Double","Zero","Stress"}
    assert report["scenarios"]["Zero"]["Costs ₹"]==0
    assert report["benchmarks"]["Momentum V1"]==report["stats"]["Net return %"]
    assert report["monte"]["paths"]==1000
    assert all(v is not None for v in report["components"].values())


def test_final_freezes_validation_without_opening_holdout(isolated,monkeypatch):
    from packages.core.lab import analytics,jobs
    from packages.core.db import engine,query
    import json,zlib
    calls=[]
    def fixture(cfg,period,*unused):
        calls.append(period)
        return dict(stats={"Sharpe":1,"Drawdown %":8,"CAGR %":5,"Costs ₹":42},
                    folds=[{"Net return %":v} for v in (1,-1,2)] if period=="Walk-forward" else [],
                    stress=[{"Drawdown %":10}],warnings=[],checksum="mock",score=50,start="a",end="b")
    monkeypatch.setattr(analytics,"run_report",fixture)
    with engine.begin() as c:
        sid=jobs.save(c,templates()[0].model_copy(update={"name":"Holdout gate fixture"}))
        validation=jobs.submit(c,jobs.RunOptions(strategy=sid,period="Walk-forward",robust=True))
    assert jobs.process_lab()
    final=jobs.RunOptions(strategy=sid,period="Final",robust=True,confirm_final=True)
    with engine.begin() as c:
        uid=jobs.submit(c,final)
        assert uid==jobs.submit(c,final)
        with pytest.raises(ValueError,match="already frozen"):
            jobs.submit(c,final.model_copy(update={"seed":18}))
    assert jobs.process_lab()
    with engine.begin() as c:
        row=query(c,"SELECT options,report FROM lab_runs WHERE id=:id",id=uid).one()
        assert row.options["validation_id"]==str(validation)
        report=json.loads(zlib.decompress(row.report))
        assert report["components"]["Consistency"]==pytest.approx(200/3)
        assert calls==["Walk-forward","Final"]


def test_lab_api(isolated,monkeypatch):
    from uuid import uuid4
    from hashlib import pbkdf2_hmac
    from fastapi.testclient import TestClient
    from apps.api.main import app,auth
    from packages.core.lab import jobs
    password=uuid4().hex
    monkeypatch.setattr(auth,"operator_hash","74657374:"+pbkdf2_hmac(
        "sha256",password.encode(),b"test",600000).hex())
    client=TestClient(app)
    assert client.get("/lab").status_code==401
    client.headers["x-quant"]="1"
    assert client.post("/login",json={"password":password}).is_success
    cfg=client.get("/lab").json()["templates"][0]
    assert client.post("/lab/validate",json=dict(cfg,script="no")).status_code==422
    saved=client.post("/lab/strategies",json=cfg).json()
    assert client.post("/lab/strategies",json=cfg).json()==saved
    run=dict(strategy=saved["id"],paths=100)
    assert client.post("/lab/runs",json=dict(run,period="Final",robust=True,confirm_final=True)).status_code==422
    uid=client.post("/lab/runs",json=run).json()["id"]
    assert jobs.process_lab()
    url="/lab/runs/"+uid
    detail=client.get(url).json()
    assert detail["status"]=="complete",detail["error"]
    assert len(detail["report"]["curve"])==1008
    assert client.post(url+"/review",json={"decision":"Approve for M6 review"}).status_code==422
    assert client.post("/lab/runs",json=run).json()["id"]==uid
    assert not jobs.process_lab()
    assert client.get(url).json()==detail
    batch=client.post("/lab/runs",json=dict(run,method="Grid",count=2)).json()["id"]
    assert jobs.process_lab()
    search=client.get("/lab/runs/"+batch).json()
    assert search["status"]=="complete" and len(search["trials"])==2
    monkeypatch.setattr(jobs,"compute",lambda job:1/0)
    bad=client.post("/lab/runs",json=dict(run,seed=20)).json()["id"]
    assert jobs.process_lab()
    assert client.get("/lab/runs/"+bad).json()["status"]=="failed"
