from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import hashlib
import pytest
from fastapi.testclient import TestClient

from test_m1 import isolated
from packages.core.db import engine,query
from packages.core.paper import engine as paper,ledger,market
from apps.api.paper import portfolio


@pytest.fixture
def desk(isolated):
    uid=uuid4()
    with engine.begin() as c:
        paper.approve(c,uid,"Fixture",market.POLICY["fingerprint"],-1)
    return uid


def step(uid,t,scenario="Normal"):
    with engine.begin() as c:
        paper.advance(c,uid,t,scenario)


def command(uid,action,order=None):
    with engine.begin() as c:
        paper.control(c,uid,action,"Operator review",order)


def test_parallel_retry_next_open_and_replay(desk):
    for t in range(2):
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda _:step(desk,t),range(3)))
        data=portfolio(desk)
        if t==0:
            assert 0<data["reserved"]<=100000000 and not data["holdings"]
            assert all(o["due"]==1 for o in data["orders"])
            assert len(data["postings"])==1
    assert len(data["sessions"])==2 and data["reserved"]==0
    fills=[p for p in data["postings"] if p["intent"]]
    assert fills and len(fills)==len(set(p["intent"] for p in fills))
    assert all(p["step"]==1 and p["cash"]+p["securities"]+p["fees"]==0 for p in fills)
    assert data["account"]["cash"]==100000000+sum(p["cash"] for p in fills)
    assert data["account"]["matched"]
    with pytest.raises(ValueError):
        step(desk,1,"Missed open")
    with pytest.raises(ValueError):
        step(desk,3)


@pytest.mark.parametrize("scenario,status",[("Thin volume","Partial"),("Missed open","Expired"),
                                            ("Stale prices","Rejected"),("Gap up","Partial")])
def test_open_checks(desk,scenario,status):
    step(desk,0)
    original=portfolio(desk)
    step(desk,1,scenario)
    data=portfolio(desk)
    assert data["reserved"]==0 and data["account"]["cash"]>=0
    orders=[o for o in data["orders"] if o["id"] in {x["id"] for x in original["orders"] if x["status"]=="Queued"}]
    assert orders and any(o["status"]==status for o in orders)
    if scenario=="Thin volume":
        assert all(o["filled"]==1 for o in orders)
    if scenario=="Gap up":
        assert all((o["filled"] or 0)<o["qty"] for o in orders)
    if scenario in ("Missed open","Stale prices"):
        assert len(data["postings"])==1
        step(desk,2)
        assert not portfolio(desk)["holdings"]


def test_halt_and_revocation_persist(desk):
    step(desk,0)
    command(desk,"cancel",next(o["id"] for o in portfolio(desk)["orders"] if o["status"]=="Queued"))
    command(desk,"halt")
    engine.dispose()
    assert portfolio(desk)["account"]["halt"] and not portfolio(desk)["reserved"]
    step(desk,1,"Stale prices")
    with pytest.raises(ValueError):
        command(desk,"resume")
    step(desk,2)
    command(desk,"resume")
    for t in range(3,6):
        step(desk,t)
    assert portfolio(desk)["reserved"]>0
    command(desk,"revoke")
    step(desk,6)
    data=portfolio(desk)
    assert not data["active"] and not data["holdings"] and not data["reserved"]
    with engine.begin() as c,pytest.raises(ValueError):
        paper.approve(c,desk,"Fixture",market.POLICY["fingerprint"],6)


def test_expiry_and_outage(desk):
    with engine.begin() as c:
        query(c,"UPDATE paper_approvals SET expires=0 WHERE account=:a",a=desk)
    step(desk,0)
    assert all(o["reason"]=="Approval inactive or expired" for o in portfolio(desk)["orders"])
    step(desk,1,"Research outage")
    data=portfolio(desk)
    assert not data["active"] and data["account"]["matched"]
    assert data["sessions"][0]["review"]["status"]=="Research unavailable"


def test_cash_and_exposure_guards(desk):
    with engine.begin() as c:
        a=paper.account(c,desk)
        a.step=0
        a.cash=1
        bars=market.session(c,desk,0,"Normal")
        review=market.review(0,bars,{},False)
        review["proposals"][0]["weight"]=11
        review["proposals"][1]["action"]="NO_TRADE"
        paper.propose(c,a,paper.approval(c,a),bars,review)
        assert not paper.queued(c,a)
        reasons=query(c,"SELECT reason FROM paper_orders WHERE account=:a",a=desk).scalars().all()
        assert len(reasons)==9 and "Issuer limit" in reasons
        assert "Insufficient unreserved cash including fees" in reasons
        from collections import Counter
        allowance,label=paper.room(a,bars,"P01","close",a.equity,Counter(P06=10000000,P11=15000000))
        assert allowance==0 and label=="Sector limit"


def test_loss_and_monitoring(desk):
    step(desk,0)
    step(desk,1)
    step(desk,2,"Market drop")
    assert portfolio(desk)["account"]["risk"]=="Daily loss limit reached"
    step(desk,3,"Research outage")
    assert portfolio(desk)["account"]["matched"]
    command(desk,"resume")
    with engine.begin() as c:
        a=paper.account(c,desk)
        a.peak=100000000
        a.equity=93000000
        paper.losses(c,a,92000000)
        assert a.risk=="Drawdown limit reached"
        assert paper.veto(a,paper.approval(c,a),4,True)==a.risk
        assert not paper.veto(a,paper.approval(c,a),4,False)


def test_mismatch_requires_repair_and_resume(desk):
    step(desk,0)
    with engine.begin() as c:
        query(c,"UPDATE paper_accounts SET cash=cash+1 WHERE id=:a",a=desk)
    step(desk,1)
    data=portfolio(desk)
    assert data["account"]["halt"]=="Ledger mismatch" and not data["reserved"]
    assert not data["account"]["matched"] and len(data["sessions"])==1
    with pytest.raises(ValueError):
        command(desk,"resume")
    command(desk,"restore")
    data=portfolio(desk)
    assert data["account"]["matched"] and data["account"]["halt"]
    command(desk,"resume")
    assert not portfolio(desk)["account"]["halt"]


def test_atomic_rollback(desk,monkeypatch):
    step(desk,0)
    orig=ledger.settle
    def interrupted(*args):
        orig(*args)
        raise RuntimeError("Simulated crash")
    monkeypatch.setattr(ledger,"settle",interrupted)
    with pytest.raises(RuntimeError):
        step(desk,1)
    assert len(portfolio(desk)["postings"])==1 and portfolio(desk)["reserved"]
    monkeypatch.setattr(ledger,"settle",orig)
    step(desk,1)
    assert portfolio(desk)["account"]["matched"]


def test_operator_approval_and_resume(isolated,monkeypatch):
    from apps.api.main import app,auth
    pw=uuid4().hex
    monkeypatch.setattr(auth,"operator_hash","74657374:"+hashlib.pbkdf2_hmac(
        "sha256",pw.encode(),b"test",600000).hex())
    client=TestClient(app)
    assert client.get("/portfolio").status_code==401
    client.headers["x-quant"]="1"
    assert client.post("/login",json={"password":pw}).is_success
    uid=str(uuid4())
    body=dict(account=uid,expected=-1,name="Paper trial",password=pw,fingerprint="wrong")
    url="/strategies/"+market.VERSION+"/approve"
    assert client.post(url,json=body).status_code==409
    body.update(fingerprint=market.POLICY["fingerprint"])
    assert client.post(url,json=body).is_success
    assert client.post("/paper/advance",json=dict(account=uid,step=0)).is_success
    assert client.get("/paper/"+uid+"/sessions/0").json()["evidence"]
    decision=dict(account=uid,reason="Review")
    assert client.post("/paper/halt",json=decision).is_success
    assert client.post("/paper/resume",json=decision).status_code==403
    assert client.post("/paper/resume",json=dict(decision,password=pw)).is_success
    assert client.get("/portfolio?account="+uid).json()["active"]


def test_mandate_cycle_and_renewal(desk):
    # Synthetic engine regression only. This is independent of the M8 trial.
    sales=0
    for t in range(market.POLICY["duration"]):
        step(desk,t)
        with engine.begin() as c:
            a=paper.account(c,desk)
            assert a.cash>=0 and len(a.positions)<=10 and ledger.matches(c,a)
            assert sum(o.reserved for o in paper.queued(c,a))<=a.cash
            for order in paper.queued(c,a):
                if order.side=="Sell":
                    assert 0<order.locked<=a.positions[order.symbol]
                    sales+=1
    state=portfolio(desk)
    assert sales>0 and len(state["sessions"])==60
    assert not state["active"] and state["reserved"]==0
    assert any(p["shares"]<0 for p in state["postings"])
    if state["account"]["risk"]:
        command(desk,"resume")
    with engine.begin() as c:
        paper.approve(c,desk,"Fixture",market.POLICY["fingerprint"],59,state["previous"])
    assert portfolio(desk)["active"]


@pytest.mark.parametrize("corruption",["missing","altered fee"])
def test_mismatch_in_postings_cannot_be_repaired_as_balance(desk,corruption):
    step(desk,0)
    step(desk,1)
    with engine.begin() as c:
        if corruption=="missing":
            query(c,"""DELETE FROM paper_postings WHERE id=(SELECT max(id) FROM paper_postings
                WHERE account=:a AND intent IS NOT NULL)""",a=desk)
        else:
            # The entry still balances. Replaying the original quote must catch the error.
            query(c,"""UPDATE paper_postings SET cash=cash-1,fees=fees+1
                WHERE account=:a AND intent IS NOT NULL""",a=desk)
    command(desk,"reconcile")
    assert not portfolio(desk)["account"]["matched"]
    with pytest.raises(ValueError):
        command(desk,"restore")
    with pytest.raises(ValueError):
        command(desk,"resume")
