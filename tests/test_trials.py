from datetime import datetime, timedelta, time
from uuid import uuid4
import pytest

from test_m1 import isolated
from packages.core.db import engine, query
from packages.core.ops import pipeline, recovery
from packages.core.paper import engine as paper, ledger
from packages.core.trials import orchestrator as run, scoring, comparison, market

START=datetime(2027,1,8,15,59,tzinfo=pipeline.IST)


def start(mode="Manual"):
    uid=uuid4()
    with engine.begin() as c:
        for _ in range(2):
            run.activate(c,uid,"Paired fixture",mode,1,time(16),27,run.fingerprint(run.mandate()),START)
    return uid


def test_forward_market():
    bars=market.snapshot(27,0,{},"Normal")
    assert len(bars)==50 and bars==market.snapshot(27,0,{},"Normal")
    stale=market.snapshot(27,1,bars,"Stale prices")
    assert all(stale[s]["close"]==b["close"] and not stale[s]["open"] for s,b in bars.items())
    assert market.snapshot(25,0,{},"Normal")!=bars
    assert sum(scoring.WEIGHTS.values())==100


def test_accelerated_full_rehearsal(isolated,monkeypatch,tmp_path):
    uid=start("Accelerated")
    for n in range(60):
        clock=START+timedelta(minutes=n+1,seconds=16 if n>1 else 0)
        if n==1:
            real=paper.advance
            def fail_after_both(*args,**kwargs):
                real(*args,**kwargs)
                if kwargs["paired"].hybrid:
                    raise RuntimeError("Interrupt second leg")
            with monkeypatch.context() as patch:
                patch.setattr(paper,"advance",fail_after_both)
                assert run.process(clock)
                with engine.begin() as c:
                    assert run.get(c,uid).completed==1
                    assert query(c,"SELECT count(*) FROM paper_postings WHERE intent IS NOT NULL").scalar()==0
                assert not run.process(clock)
            engine.dispose()
            clock+=timedelta(seconds=16)
        assert run.process(clock)
        assert not run.process(clock)
        with engine.begin() as c:
            t=run.get(c,uid)
            assert t.completed==n+1, t.issue
    with engine.begin() as c:
        t=run.get(c,uid)
        pair=run.verify(c,t,full=True)
        assert t.state=="Complete" and not t.due and t.evaluation["verdict"]
        assert all(ledger.matches(c,a) and not paper.queued(c,a) for a in pair.values())
        days,weeks=comparison.history(c,uid)
        assert len(days)==60 and len(weeks)==12
        assert len(comparison.candidates(c,pair["Astra"].id))==12
        assert {x["period"] for x in query(c,"SELECT options FROM lab_runs").scalars()}=={"Development","Walk-forward"}
        assert t.evaluation==scoring.report(days,weeks,True)
        assert all(0<=t.evaluation[s]["total"]<=100 and t.evaluation[s]["fills"] for s in scoring.SIDES)
        assert days[15]["metrics"]["Astra"]["abstain"] and not days[15]["metrics"]["Baseline"]["abstain"]
        assert days[22]["metrics"]["Baseline"]["abstain"]
        assert {x["phase"] for x in days}==set(market.PHASES)
        assert any(x["estimate"] is not None for x in comparison.interventions(c,uid))
        assert query(c,"SELECT count(*)=count(DISTINCT intent) FROM paper_postings WHERE intent IS NOT NULL").scalar()
        from apps.api.trials import details
        from packages.core.trials import reports
        model=details(c,uid)
        assert not model["integrity"]
        assert len(reports.csv_bytes(model).splitlines())==121
        assert reports.pdf(model).startswith(b"%PDF")
        run.command(c,uid,"Decide",60,"More evidence needed",decision="Extend")
        monkeypatch.setenv("AIQUANT_BACKUP_DIR",str(tmp_path))
        monkeypatch.setenv("AIQUANT_RECOVERY_KEY_FILE",str(tmp_path/"key"))
        total=query(c,"SELECT count(*) FROM paper_accounts").scalar()
        assert recovery.rehearse(c,recovery.snapshot(c))==total


def test_manual_controls_and_isolation(isolated):
    uid=start()
    with engine.begin() as c:
        t=run.get(c,uid)
        pair=run.verify(c,t)
        a=pair["Astra"]
        with pytest.raises(ValueError):
            paper.advance(c,a.id,0,"Normal")
        with pytest.raises(ValueError):
            pipeline.configure(c,a.id,"Scheduled",1,time(16),False,False,1)
        run.command(c,uid,"Advance",0)
        run.command(c,uid,"Advance",0)
        assert run.get(c,uid).completed==1
        assert paper.queued(c,pair["Baseline"])
        run.command(c,uid,"Stop",0)
        assert not any(paper.queued(c,x) for x in pair.values())
        with pytest.raises(ValueError):
            run.command(c,uid,"Advance",1)
        run.command(c,uid,"Resume",1,"Tested")
        run.command(c,uid,"Pause",1)
        assert run.get(c,uid).state=="Paused"


def test_refresh_while_pair_advances(isolated):
    from apps.api.trials import details
    uid=start()
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as reader:
        assert run.get(reader,uid,False).completed==0
        with engine.begin() as writer:
            run.command(writer,uid,"Advance",0)
        view=details(reader,uid)
        assert not view["integrity"] and not view["days"]
    with engine.begin() as c:
        assert len(details(c,uid)["days"])==1
        run.command(c,uid,"Pause",1)


def test_missed_and_blocked(isolated):
    uid=start("Scheduled")
    clock=START+timedelta(days=3,minutes=2)
    assert run.process(clock)
    with engine.begin() as c:
        t=run.get(c,uid)
        assert t.completed==1
        row=comparison.history(c,uid)[0][0]
        assert row["scenario"]=="Missed open" and row["metrics"]["Astra"]["abstain"]
        account=run.verify(c,t)["Baseline"]
        query(c,"UPDATE paper_accounts SET cash=cash-1 WHERE id=:id",id=account.id)
    assert run.process(clock)
    with engine.begin() as c:
        assert run.get(c,uid).state=="Blocked"
        with pytest.raises(ValueError):
            run.command(c,uid,"Resume",1,"Invalid")
        query(c,"UPDATE paper_accounts SET cash=cash+1 WHERE id=:id",id=account.id)
        run.command(c,uid,"Resume",1,"Balances restored")
        run.command(c,uid,"Pause",1)


def test_independent_risk_and_frozen_policy(isolated,monkeypatch):
    uid=start()
    with engine.begin() as c:
        pair=run.verify(c,run.get(c,uid))
        query(c,"UPDATE paper_accounts SET peak=equity*2 WHERE id=:id",id=pair["Astra"].id)
        run.command(c,uid,"Advance",0)
        pair=run.verify(c,run.get(c,uid))
        assert pair["Astra"].risk and not pair["Baseline"].risk
        assert paper.queued(c,pair["Baseline"]) and not paper.queued(c,pair["Astra"])
        run.command(c,uid,"Release",1,"Reviewed test drawdown","Astra")
        assert not run.verify(c,run.get(c,uid))["Astra"].risk
        with monkeypatch.context() as patch:
            patch.setattr(pipeline,"HYBRID","different")
            run.command(c,uid,"Advance",1)
            assert run.get(c,uid).state=="Blocked"
            assert run.get(c,uid).completed==1
        run.command(c,uid,"Resume",1,"Original committee restored")
        run.command(c,uid,"Stop",1)


def test_auth_evidence_and_exports(isolated,monkeypatch):
    from fastapi.testclient import TestClient
    from apps.api.main import app,auth
    import hashlib
    pw=uuid4().hex
    monkeypatch.setattr(auth,"operator_hash","74657374:"+hashlib.pbkdf2_hmac(
        "sha256",pw.encode(),b"test",600000).hex())
    client=TestClient(app)
    assert client.get("/trials").status_code==401
    client.headers["x-quant"]="1"
    assert client.post("/login",json={"password":pw}).is_success
    w=client.get("/trials").json()
    uid=str(uuid4())
    body=dict(id=uid,name="Isolated",mode="Manual",minutes=1,at="16:00",seed=11,
              password=pw,expected=w["expected"])
    assert client.post("/trials",json=dict(body,password="invalid")).status_code==403
    assert client.post("/trials",json=dict(body,expected="stale")).status_code==409
    assert client.post("/trials",json=body).is_success
    path="/trials/"+uid
    assert client.get(path+"/sessions/0").status_code==404
    assert client.post(path,json=dict(action="Advance",expected=0)).is_success
    packet=client.get(path+"/sessions/0").json()
    assert len(packet["snapshot"])==50
    assert packet["Baseline"]["review"]["review"]["cutoff"]==packet["Astra"]["review"]["review"]["cutoff"]
    assert client.get(path+"/sessions/1").status_code==404
    assert client.get(path+"/export/pdf").status_code==409
    assert client.get("/ops").json()["accounts"]==[]
    assert client.get("/portfolio").json()["accounts"]==[]
    assert client.post(path,json=dict(action="Stop",expected=1)).is_success
    assert client.post(path,json=dict(action="Resume",expected=1,reason="Check")).status_code==403
    assert len(client.get(path+"/export/csv").content.splitlines())==3
