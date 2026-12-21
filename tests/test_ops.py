from datetime import datetime,timedelta,time
from pathlib import Path
from uuid import uuid4
import pytest

from test_m1 import isolated
from packages.core.db import engine,query
from packages.core.paper import engine as paper,market,ledger
from packages.core.ops import pipeline as ops,recovery

START=datetime(2027,1,8,15,59,tzinfo=ops.IST)


def start(mode="Accelerated",learning=False):
    uid=uuid4()
    with engine.begin() as c:
        paper.approve(c,uid,"M7 regression",market.POLICY["fingerprint"],-1)
        auth=paper.approval(c,paper.account(c,uid))
        ops.configure(c,uid,mode,1,time(16),True,learning,auth.id,START)
    return uid


def stop(uid):
    with engine.begin() as c:
        ops.pause(c,uid,"Test complete")


def test_five_unattended_and_recovery(isolated,monkeypatch):
    uid=start(learning=True)
    with engine.begin() as c,pytest.raises(ValueError):
        paper.advance(c,uid,0,"Normal")
    for i in range(5):
        now=START+timedelta(minutes=i+1,seconds=16 if i>1 else 0)
        ops.schedule_due(now)
        ops.schedule_due(now)
        if i==1:
            with monkeypatch.context() as patch:
                real=ledger.settle
                def crash(*args):
                    real(*args)
                    raise RuntimeError("Interrupted after posting")
                patch.setattr(ledger,"settle",crash)
                assert ops.process(now)
                assert not ops.process(now)
            engine.dispose()
            now+=timedelta(seconds=16)
        assert ops.process(now)
        assert not ops.process(now)
    stop(uid)
    with engine.begin() as c:
        a=paper.account(c,uid)
        assert a.step==4 and ledger.matches(c,a) and a.positions
        runs=query(c,"SELECT * FROM ops_runs WHERE account=:a ORDER BY step",a=uid).all()
        assert len(runs)==5 and all(r.status=="complete" and len(r.stages)>=6 for r in runs)
        assert runs[1].attempts==2 and runs[0].cost>0
        assert len(runs[0].screen)==50
        review=query(c,"SELECT review FROM paper_sessions WHERE account=:a AND step=0",a=uid).scalar()
        assert review["decisions"] and all(x["weight"]<=x["original"] for x in review["decisions"])
        assert query(c,"SELECT count(*) FROM ops_candidates").scalar()==1
        assert {o["period"] for o in query(c,"SELECT options FROM lab_runs").scalars()}=={"Development","Walk-forward"}
        assert query(c,"SELECT count(*) FROM ops_backups b JOIN ops_runs r ON r.id=b.run WHERE r.account=:a",a=uid).scalar()==5
        assert query(c,"SELECT count(*) FROM paper_postings WHERE intent IS NOT NULL AND account=:a",a=uid).scalar()==len(a.positions)
        from apps.api.operations import state
        assert state(c,uid)["candidates"][0]["gate"]=="Testing"


def test_backup_clean_restore_and_damage(isolated,tmp_path,monkeypatch):
    from cryptography.fernet import InvalidToken
    raw=tmp_path/"review"
    raw.mkdir()
    (raw/"review.csv").write_text("simulated")
    monkeypatch.setenv("AIQUANT_REVIEW_DIR",str(raw))
    uid=start("Manual")
    with engine.begin() as c:
        paper.advance(c,uid,0,"Normal")
        paper.advance(c,uid,1,"Normal")
        original=query(c,"SELECT count(*) FROM paper_accounts").scalar()
    assert recovery.backup_one()
    with engine.begin() as c:
        row=query(c,"SELECT * FROM ops_backups ORDER BY id LIMIT 1").first()
        assert row.status=="verified",row.error
        path=recovery.folder()/row.filename
        archive,manifest=recovery.check(path)
        assert archive.read("evidence/review.csv")==b"simulated"
        assert "logins.csv" not in manifest["hashes"]
        assert recovery.rehearse(c,path)==original
        assert query(c,"SELECT count(*) FROM paper_accounts").scalar()==original
        with pytest.raises(ValueError):
            recovery.restore(c,path)
        broken=tmp_path/"test.aqb"
        broken.write_bytes(path.read_bytes()[:-10])
        with pytest.raises(InvalidToken):
            recovery.check(broken)


def test_missed_open_pause_and_halt(isolated):
    uid=start("Scheduled")
    now=START+timedelta(minutes=1)
    ops.schedule_due(now)
    assert ops.process(now)
    assert ops.next_due(now,"Scheduled",1,time(16)).weekday()==0
    late=now+timedelta(days=4)
    ops.schedule_due(late)
    assert ops.process(late)
    with engine.begin() as c:
        a=paper.account(c,uid)
        assert a.step==1 and not a.positions
        assert query(c,"SELECT count(*) FROM paper_orders WHERE account=:a AND status='Expired'",a=uid).scalar()>0
        paper.control(c,uid,"halt","Test")
    ops.schedule_due(late)
    assert not ops.process(late)


def test_budget_hold(isolated):
    uid=start()
    with engine.begin() as c:
        query(c,"UPDATE ops_settings SET daily=0")
    now=START+timedelta(minutes=1)
    ops.schedule_due(now)
    assert ops.process(now)
    stop(uid)
    with engine.begin() as c:
        assert not paper.queued(c,paper.account(c,uid))
        assert query(c,"SELECT summary FROM ops_runs WHERE account=:a",a=uid).scalar()["review"]=="Budget hold"
        query(c,"UPDATE ops_settings SET daily=200")


def test_rotation():
    paths=[Path("aq-"+(START+timedelta(days=i)).strftime("%Y%m%dT%H%M%S")+"-session-test.aqb") for i in range(110)]
    keep=recovery.retention(paths)
    assert set(paths[-7:])<=keep and len(keep)<=14 and len(keep)>7


def test_repeated_failures_suspend(isolated,monkeypatch):
    uid=start()
    def fail(*args,**kwargs):
        raise RuntimeError()
    monkeypatch.setattr(paper,"advance",fail)
    for seconds in (60,75,105):
        now=START+timedelta(seconds=seconds)
        ops.schedule_due(now)
        assert ops.process(now)
    with engine.begin() as c:
        assert not query(c,"SELECT running FROM ops_plans WHERE account=:a",a=uid).scalar()
        assert query(c,"SELECT status FROM ops_runs WHERE account=:a",a=uid).scalar()=="failed"
        assert query(c,"SELECT occurrences FROM ops_alerts WHERE account=:a",a=uid).scalar()==3


def test_controls_and_incident_acknowledgement(isolated,monkeypatch):
    from fastapi.testclient import TestClient
    from apps.api.main import app,auth
    import hashlib
    pw=uuid4().hex
    monkeypatch.setattr(auth,"operator_hash","74657374:"+hashlib.pbkdf2_hmac(
        "sha256",pw.encode(),b"test",600000).hex())
    uid=start("Manual")
    client=TestClient(app)
    assert client.get("/ops").status_code==401
    client.headers["x-quant"]="1"
    assert client.post("/login",json={"password":pw}).is_success
    value=client.get("/ops?account="+str(uid)).json()
    body=dict(account=str(uid),approval=value["current"]["approval"],mode="Scheduled",
              hybrid=True,learning=False,at="16:00",minutes=1,password=pw)
    assert client.post("/ops/configure",json=dict(body,approval=0)).status_code==409
    assert client.post("/ops/configure",json=body).is_success
    assert client.post("/paper/halt",json=dict(account=str(uid),reason="Manual halt")).is_success
    state=client.get("/ops?account="+str(uid)).json()
    assert not state["current"]["running"]
    alert=next(x for x in state["alerts"] if x["account"]==str(uid))
    path="/ops/incidents/"+str(alert["id"])
    assert client.post(path,json={"resolution":"Seen"}).status_code==409
    assert client.post(path,json={}).is_success
    assert client.post(path,json={"resolution":"Investigated"}).is_success
    assert client.get("/ops?account="+str(uid)).json()["current"]["halt"]
