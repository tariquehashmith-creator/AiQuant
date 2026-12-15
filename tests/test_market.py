from datetime import datetime, timezone
from pathlib import Path
from hashlib import sha256
from uuid import uuid4

import pytest

from packages.core.market import parse
from packages.core.db import engine, query
from test_m1 import isolated

sample = Path("fixtures/market.csv").read_text()
now = datetime(2026,12,15,tzinfo=timezone.utc)


def test_m1_upgrade_preserves_existing_report(isolated):
    from alembic import command
    from alembic.config import Config
    from packages.core.demo import enqueue, process_one

    config = Config("alembic.ini")
    command.downgrade(config, "001")
    uid = enqueue("legacy-demo")
    assert process_one()
    with engine.connect() as c:
        before = query(c, "SELECT report FROM runs WHERE id=:id", id=uid).scalar_one()
    command.upgrade(config, "head")
    with engine.connect() as c:
        assert query(c, "SELECT report FROM runs WHERE id=:id", id=uid).scalar_one() == before
        assert query(c, "SELECT count(*) FROM bars").scalar_one() == 3
        assert query(c, "SELECT count(*) FROM market_imports").scalar_one() == 0


def test_quarantine():
    rows, issues = parse(sample.encode(), now)
    assert set(issues.values()) == {"Duplicate", "Outside trading calendar"}
    assert len([r for r in rows if r["kind"]=="bar"]) == 4
    broken = sample.replace("318.65,5230", "318.65,-3").replace("2026-12-10T15:34", "2026-12-13T15:34")
    _, issues = parse(broken.encode(), now)
    assert "Invalid volume" in issues.values()
    assert any("Stale" in msg for msg in issues.values())
    conflict = sample.replace("245.80","999.99",1)
    rows, issues = parse(conflict.encode(), now)
    assert list(issues.values()).count("Conflicting records") == 2
    assert not any(r["close"] in ("245.80","999.99") for r in rows)


def test_calendar_required():
    with pytest.raises(ValueError):
        parse(sample.replace("session,", "holiday,").encode(), now)
    with pytest.raises(ValueError):
        parse(b"unrecognized,header", now)


def test_import_and_reconstruction(isolated, monkeypatch):
    import hashlib
    from fastapi.testclient import TestClient
    password = uuid4().hex
    key = hashlib.pbkdf2_hmac("sha256",password.encode(),b"test",600000)
    monkeypatch.setenv("OPERATOR_HASH","74657374:"+key.hex())
    from apps.api.main import app, auth
    monkeypatch.setattr(auth,"operator_hash","74657374:"+key.hex())
    client = TestClient(app)
    client.headers["X-Quant"]="1"
    assert client.get("/market/sample").status_code == 401
    assert client.post("/login",json={"password":password}).status_code == 200
    provider = dict(name="Synthetic",terms="Fixture",cost="Free",retention="Local",
                    refresh="Manual",automation=False,third_party_ai=False,storage_permitted=False)
    body = dict(provider=provider,content=sample)
    assert client.post("/market",json=body).status_code == 403
    provider["storage_permitted"]=True
    assert client.post("/market",json=dict(body,content="wrong")).status_code == 422
    uid=client.post("/market",json=body).json()["id"]
    assert client.post("/market",json=body).json()["id"] == uid
    assert len(client.get("/market").json()) == 1
    url="/market/"+uid
    report=client.get(url).json()
    cells={(r["symbol"], r["day"]):r for r in report["cells"]}
    assert len(cells)==5
    assert report["holidays"] == ["2026-12-11"]
    assert cells["ASTER","2026-12-10"]["adjusted"]=="241.2000"
    assert cells["ASTER","2026-12-10"]["raw"]=="482.40"
    assert cells["ASTERNEW","2026-12-14"]["id"]=="AQ01"
    assert cells["CEDAR","2026-12-14"]["status"]=="Missing"
    assert ("ELM","2026-12-14") not in cells
    assert report["filings"][0]["value"]=="report-v2"
    assert {a["kind"] for a in report["actions"]}=={"dividend","split"}
    assert report["source"]==sha256(sample.encode()).hexdigest()
    with engine.connect() as c:
        assert bytes(query(c,"SELECT raw_data FROM snapshots WHERE hash=:h",h=report["source"]).scalar_one())==sample.encode()
    early={"cutoff":"2026-12-10T18:00:00+05:30"}
    assert client.get(url,params=early).status_code==422
    early["historical"]=True
    first=client.get(url,params=early).json()
    assert first["filings"][0]["value"]=="report-v1"
    assert first["cells"][0]["adjusted"]=="482.4000"
    assert not first["actions"]
    replacement=dict(body,content=sample.replace("report-v2","report-v3"))
    assert client.post("/market",json=replacement).json()["id"]!=uid
    assert client.get(url,params=early).json()==first
    assert client.get(url).json()["filings"]==report["filings"]
