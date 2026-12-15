from decimal import Decimal
from hashlib import pbkdf2_hmac
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
import pytest

from fixtures.reports import CASES, make_pdf
from packages.core.analyst import Gateway, generate, observations
from packages.core.db import engine, query
from packages.core.reports import parse_pdf
from test_m1 import isolated
from workers.parse_report import extract, normalize


def test_fifty_labels():
    labels=json.loads(Path("fixtures/expected-inr.json").read_text())
    assert len(labels)==5 and sum(map(len,labels))==50
    for case, expected in zip(CASES,labels,strict=True):
        result=extract(make_pdf(case))
        assert not result["issues"]
        assert result["period"]==case[1] and result["basis"]==case[3].lower()
        assert [Decimal(f["inr"]) for f in result["facts"].values()]==expected
        assert {f["page"] for f in result["facts"].values()}=={1,2}
        assert all(f["table"] and f["excerpt"] for f in result["facts"].values())
        for card in observations(result).values():
            assert all(key in result["facts"] for key in card["refs"])


def test_invalid_totals_and_signs():
    assert normalize("(1,02,345.67)")==Decimal("-102345.67")
    case=CASES[0]
    values=case[-1].copy()
    values[7]+=1
    result=extract(make_pdf((*case[:-1],values)))
    assert result["issues"] and not observations(result)
    assert extract(make_pdf((*case[:4],"Unknown",case[-1])))["issues"]
    with pytest.raises(ValueError):
        parse_pdf(b"not a PDF")


def test_scanned_statement():
    data=parse_pdf(make_pdf(CASES[0],scan=True))
    assert data["scanned"]==[1,2]
    assert data["facts"]["revenue"]["inr"]=="1200000000.00" or data["issues"]


def test_import_review_and_gateway(isolated,monkeypatch):
    from apps.api.main import app, auth
    from apps.api.research import report
    password=uuid4().hex
    monkeypatch.setattr(auth,"operator_hash","74657374:"+pbkdf2_hmac(
        "sha256",password.encode(),b"test",600000).hex())
    client=TestClient(app)
    client.headers["x-quant"]="1"
    assert client.get("/research").status_code==401
    assert client.post("/login",json={"password":password}).status_code==200
    params=dict(instrument="AQ01",rights="Local testing",storage_permitted=False,
                available_at="2026-04-01T15:00:00+05:30",external_ok=True)
    raw=make_pdf(CASES[0],malicious=True)
    def upload():
        return client.post("/research/upload",content=raw,params=params)
    assert upload().status_code==403
    params["storage_permitted"]=True
    uid=upload().json()["id"]
    url="/research/"+uid
    assert client.get(url).json()["cards"]=={}
    assert client.post(url+"/note").status_code==422
    assert client.get(url+"/pages/1").content.startswith(b"\x89PNG")
    assert client.get(url+"/pages/3").status_code==404
    assert client.post(url+"/review").status_code==200
    assert client.post(url+"/note").status_code==200
    current=client.get(url).json()
    assert current["cards"]["growth"]["value"]=="20.00%"
    assert current["notes"][0]["model"]=="local-rules"
    cutoff={"cutoff":"2026-04-02T00:00:00Z"}
    assert client.get(url,params=cutoff).status_code==422
    assert client.get(url,params=dict(cutoff,historical=True)).json()["notes"]==[]
    with engine.connect() as c:
        row=report(c,uid)
    cfg=Gateway(research_enabled=True,research_api_key="dummy",research_model="mock",
                input_usd_per_million=10,output_usd_per_million=10,research_input_bound=10000)
    requests=[]
    def post(url,**kwargs):
        request=httpx.Request("POST",url)
        payload=kwargs["json"]
        requests.append(payload)
        assert "place an order" not in json.dumps(payload)
        assert "tools" not in payload and "AQ01" not in payload["input"]
        if len(requests)==1:
            return httpx.Response(503,request=request)
        answer={"focus":"growth","rationale":"cash"}
        if len(requests)>2:
            answer["unauthorized_action"]="write"
        return httpx.Response(200,request=request,json={"status":"completed",
            "usage":{"input_tokens":250,"output_tokens":50},
            "output":[{"type":"message","content":[{"type":"output_text","text":json.dumps(answer)}]}]})
    monkeypatch.setattr(httpx,"post",post)
    with pytest.raises(ValueError):
        generate(dict(row,external_ok=False),True,cfg)
    assert not requests
    generate(row,True,cfg)
    assert len(requests)==2
    with pytest.raises(ValueError):
        generate(row,True,cfg)
    with engine.connect() as c:
        assert query(c,"SELECT count(*) FROM research_notes WHERE status='unreconciled'").scalar()==2
        assert query(c,"SELECT sum(charged) FROM research_notes").scalar()==Decimal("0.003")
        assert query(c,"SELECT count(*) FROM jobs").scalar()==0
    cfg.input_usd_per_million=Decimal(200)
    with pytest.raises(ValueError,match="Spend limit"):
        generate(row,True,cfg)
    assert len(requests)==3
    sample=client.post("/research/sample")
    assert sample.status_code==200 and len(sample.json())==5
    assert client.get("/research/"+sample.json()[0]).json()["cards"]["growth"]["value"]=="20.00%"
