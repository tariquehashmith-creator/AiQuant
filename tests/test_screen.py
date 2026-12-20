from copy import deepcopy
from datetime import date,datetime
from hashlib import pbkdf2_hmac
from uuid import uuid4

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient
from fixtures.universe import universe
from packages.core import committee
from packages.core.db import engine,query
from packages.core.market import IST
from packages.core.screen import screen,Profile,PRESETS,ANCHORS
from packages.core.screen_jobs import process_screen,schedule_due,latest
from test_m1 import isolated

DAY = date(2026,12,18)
PROFILE = Profile(name="Balanced",weights=PRESETS["Balanced"])


@pytest.fixture(scope="module")
def data():
    return universe(DAY)


def test_history_and_rank(data):
    assert len(data["companies"])==50 and len(data["sessions"])==520
    rows = screen(data,str(DAY),PROFILE)
    assert len(rows)==50 and [r["rank"] for r in rows if r["shortlisted"]]==[1,2,3,4,5]
    assert all(r["score"]>=75 and not r["reasons"] for r in rows[:5])
    assert {r["reasons"][0] for r in rows if r["reasons"]} >= {
        "Insufficient turnover","Missing reviewed statement","Conflicting units",
        "Unresolved corporate action","Incomplete price history","Inactive listing","Stale statement"}
    assert not any(r["shortlisted"] for r in screen(data,str(DAY),PROFILE.model_copy(update={"threshold":100})))
    earlier = data["sessions"][-2]
    first = screen(data,earlier,PROFILE)
    later = deepcopy(data)
    later["companies"][0]["bars"][str(DAY)][3] = 50000
    later["companies"][0]["reports"].append(dict(published=str(DAY),period=earlier))
    assert screen(later,earlier,PROFILE)==first
    assert screen(universe(date.fromisoformat(earlier)),earlier,PROFILE)==first


def test_simple_returns_and_ties(data):
    copy = deepcopy(data)
    copy["companies"] = copy["companies"][:2]
    sessions = copy["sessions"]
    for company in copy["companies"]:
        company["reports"] = copy["companies"][0]["reports"]
        company["bars"] = {d:[200,200,200,200,500000] if d<sessions[-10] else
                           [100,100,100,100,1000000] for d in sessions}
        company["actions"] = [dict(day=sessions[-10],kind="split",value=2)]
    a,b = screen(copy,str(DAY),PROFILE)
    assert a["symbol"]=="SIM01" and a["score"]==b["score"]
    assert a["metrics"]["Short return %"]==a["metrics"]["Drawdown %"]==0
    assert a["metrics"]["Short turnover Cr"]==10
    assert a["parts"]["Short turnover Cr"]==[40,50,45]
    assert a["scores"]["Momentum"]==pytest.approx((50+47.222+45)/3,abs=0.01)
    assert a["score"]==round(sum(a["scores"][k]*w for k,w in
        zip(("Fundamentals","Momentum","Stability","Liquidity"),PROFILE.weights))/100,2)
    for values in (dict(weights=[0,0,0,0]),dict(windows=[20,20,30]),
                   dict(anchors={**ANCHORS,"Growth %":[0,0]})):
        with pytest.raises(ValidationError):
            Profile.model_validate({**PROFILE.model_dump(),**values})


def test_committee_abstains(data,monkeypatch):
    row = screen(data,str(DAY),PROFILE)[0]
    def run(**kwargs):
        return committee.review(row,str(DAY),**kwargs)
    result = run()
    assert result["baseline"]==result["roles"][0]["view"] and len(result["roles"])==6
    assert result["cost"]==0 and result["expires"]=="2026-12-21"
    assert run(budget=0)["decision"]==committee.HOLD
    assert committee.review(dict(row,report=None),str(DAY))["decision"]==committee.HOLD
    assert committee.review(dict(row,report={"unit":"conflict"}),str(DAY))["decision"]==committee.HOLD
    monkeypatch.setattr(committee,"scripted",lambda *args:dict(view="Favourable",text="x",refs=["unknown"]))
    assert run()["decision"]==committee.HOLD
    def timeout(*args):
        raise TimeoutError
    monkeypatch.setattr(committee,"scripted",timeout)
    assert run()["decision"]==committee.HOLD


def test_schedule_recovery(isolated):
    friday = datetime(2026,12,18,16,0,tzinfo=IST)
    assert latest(friday.replace(hour=14))==date(2026,12,17)
    schedule_due(friday)
    schedule_due(friday)
    schedule_due(friday.replace(day=22))
    with engine.begin() as c:
        days = query(c,"SELECT session_day FROM screen_runs ORDER BY session_day").scalars().all()
        assert days==[DAY,date(2026,12,21),date(2026,12,22)]
        query(c,"UPDATE screen_runs SET due=now()+interval '5 days'")
        query(c,"UPDATE screen_runs SET due=now()-interval '1 day' WHERE session_day=:d",d=DAY)
    # A worker losing its transaction releases the claim without exposing partial work.
    from packages.core.screen_jobs import advance
    with engine.connect() as c:
        job=query(c,"SELECT * FROM screen_runs WHERE session_day=:d FOR UPDATE",d=DAY).one()
        advance(c,job)
        assert not process_screen()
        c.rollback()
    assert process_screen()
    with engine.connect() as c:
        assert query(c,"SELECT stage FROM screen_runs WHERE session_day=:d",d=DAY).scalar()==1
    for _ in range(4):
        assert process_screen()
    assert not process_screen()
    with engine.connect() as c:
        assert query(c,"SELECT status FROM screen_runs WHERE session_day=:d",d=DAY).scalar()=="complete"


def test_screen_api(isolated,monkeypatch):
    from apps.api.main import app,auth
    password=uuid4().hex
    monkeypatch.setattr(auth,"operator_hash","74657374:"+pbkdf2_hmac(
        "sha256",password.encode(),b"test",600000).hex())
    client=TestClient(app)
    client.headers["x-quant"]="1"
    assert client.get("/screener").status_code==401
    assert client.post("/login",json={"password":password}).status_code==200
    state=client.get("/screener").json()
    assert len(state["profiles"])==3
    cfg=PROFILE.model_dump()
    profile=client.post("/screener/profiles",json=cfg).json()["id"]
    assert client.get("/screener").json()["profiles"][0]["version"]==2
    assert client.post("/screener/schedule",json=dict(enabled=False,at_time="16:15",profile=profile)).is_success
    def submit(symbol=None,profile_id=profile):
        url="/screener/runs"
        payload=dict(day=str(DAY),profile=profile_id,symbol=symbol)
        client.headers["idempotency-key"]=str(uuid4())
        uid=client.post(url,json=payload).json()["id"]
        assert client.post(url,json=payload).json()["id"]==uid
        assert client.post(url,json=dict(payload,profile=1)).status_code==422
        for _ in range(5):
            assert process_screen()
        detail=client.get(url+"/"+uid).json()
        assert detail["status"]=="complete" and detail["mode"]=="reconstruction"
        return detail
    first=submit()
    decisions=first["result"]["decisions"]
    assert len(decisions)==5
    comparison=client.get("/screener/runs/"+first["id"]+"/compare?profile=1").json()
    assert len(comparison)==50
    assert all(comparison[r["symbol"]]["score"]==r["score"] for r in first["result"]["rows"])
    bad=submit("SIM47")
    assert bad["result"]["decisions"]["SIM47"]["decision"]==committee.HOLD
    assert len(submit("SIM20")["result"]["decisions"])==1
    limited=client.post("/screener/profiles",json=dict(cfg,name="No capacity",role_budget=0)).json()["id"]
    held=submit("SIM01",limited)["result"]["decisions"]["SIM01"]
    assert held["decision"]==committee.HOLD and "budget" in held["reason"]
    monkeypatch.setattr(committee,"review",lambda *args:pytest.fail("Unexpected invocation"))
    assert client.get("/screener/runs/"+first["id"]).json()==first
    assert all(r["cached"] for r in submit()["result"]["decisions"].values())
    assert client.get("/screener/runs").is_success
    with engine.connect() as c:
        assert query(c,"SELECT count(*) FROM research_notes").scalar()==0
