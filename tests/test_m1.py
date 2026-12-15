import os
import subprocess
import sys
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from packages.core.db import engine, query, settings
from packages.core.demo import enqueue, process_one, validate


@pytest.fixture(scope="module")
def isolated():
    # Isolate migrations, including the downgrade, from the operator's schema.
    schema = "test_" + uuid4().hex
    with engine.begin() as conn:
        query(conn, f"CREATE SCHEMA {schema}")
    old = os.environ.get("PGOPTIONS")
    os.environ["PGOPTIONS"] = f"-c search_path={schema}"
    os.environ["DATABASE_URL"] = settings.database_url
    engine.dispose()
    config = Config("alembic.ini")
    try:
        command.upgrade(config, "head")
        yield
        command.downgrade(config, "base")
        with engine.connect() as c:
            assert query(c, "SELECT to_regclass('bars')").scalar() is None
    finally:
        engine.dispose()
        if old is None:
            os.environ.pop("PGOPTIONS")
        else:
            os.environ["PGOPTIONS"] = old
        with engine.begin() as conn:
            query(conn, f"DROP SCHEMA {schema} CASCADE")


def test_missing_and_duplicate():
    data = dict(instruments=["X", "Y"], sessions=["a"], prices=[["X","a","1"]]*2)
    assert [r[-1] for r in validate(data)] == ["Accepted", "Duplicate", "Missing"]


def test_paper_only():
    from packages.core.db import Settings
    with pytest.raises(ValueError):
        Settings(mode="live")
    with pytest.raises(ValueError):
        Settings(model="remote")


def test_crash_recovery_and_api(isolated, monkeypatch):
    import hashlib
    password = uuid4().hex
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), b"test", 600000)
    monkeypatch.setenv("OPERATOR_HASH", "74657374:" + key.hex())
    from apps.api.main import app, auth
    monkeypatch.setattr(auth, "operator_hash", "74657374:" + key.hex())
    client = TestClient(app)
    assert client.get("/runs").status_code == 401
    assert client.post("/login", json={"password":password}).status_code == 403
    client.headers["x-quant"] = "1"
    assert client.post("/login", json={"password":"bad"}).status_code == 401
    assert client.post("/login", json={"password":password}).status_code == 200
    client.headers["idempotency-key"] = str(uuid4())
    uid = client.post("/runs").json()["id"]
    assert client.post("/runs").json()["id"] == uid
    crash = """
import os
import packages.core.demo as demo
def crash(*args):
    os._exit(42)
demo.FakeModel.explain = crash
demo.process_one()
"""
    assert subprocess.run([sys.executable, "-c", crash], timeout=30).returncode == 42
    # PostgreSQL may still be cleaning up the dead process. Wait for its claim
    # to be released before asserting that a SKIP LOCKED worker can pick it up.
    with engine.begin() as c:
        query(c, "SET LOCAL lock_timeout='10s'")
        assert query(c, "SELECT status FROM jobs WHERE id=:id FOR UPDATE", id=uid).scalar_one()=="queued"
        assert query(c, "SELECT count(*) FROM bars").scalar() == 0
    assert process_one()
    report = client.get("/audit/"+uid).json()
    assert report["status"] == "complete", report
    assert (report["added"], report["splits"]) == (3,1)
    assert [r["result"] for r in report["rows"]] == ["Accepted"]*3+["Duplicate","Missing"]
    assert [s["symbol"] for s in report["report"]["screen"] if s["eligible"]] == ["AQ01"]
    second = enqueue(str(uuid4()))
    assert process_one() and not process_one()
    replay = client.get(f"/runs/{second}").json()
    assert (replay["added"], replay["splits"]) == (0,0)
    assert replay["report"] == report["report"]
    assert client.get("/runs/"+uid).json() == report
    client.post("/logout")
    assert client.get("/runs").status_code == 401
