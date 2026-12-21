import hashlib
import hmac
import secrets
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from packages.core.db import engine, query
from packages.core.demo import enqueue
from apps.api.market import router as market_router
from apps.api.research import router as research_router
from apps.api.screener import router as screen_router
from apps.api.lab import router as lab_router
from apps.api.paper import paper_router
from apps.api.operations import router as operations_router
from apps.api.trials import router as trial_router
from apps.api.real import router as real_router


class Auth(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    operator_hash: str


class Credentials(BaseModel):
    password: str = Field(max_length=256)


auth = Auth()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def protect(request: Request, call_next):
    # Cross-origin HTML forms cannot send this header. No CORS is enabled.
    if request.method != "GET" and request.headers.get("x-quant") != "1":
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def operator(request: Request):
    key = digest(request.cookies.get("quant_session", ""))
    with engine.connect() as c:
        if not query(c, "SELECT 1 FROM logins WHERE token=:key AND expires>now()", key=key).scalar():
            raise HTTPException(401)
    return key


app.include_router(market_router, dependencies=[Depends(operator)])
app.include_router(research_router, dependencies=[Depends(operator)])
app.include_router(screen_router, dependencies=[Depends(operator)])
app.include_router(lab_router, dependencies=[Depends(operator)])


@app.get("/health")
def health():
    with engine.connect() as c:
        query(c, "SELECT id FROM jobs LIMIT 1")
    return {"mode": "paper"}


def authenticate(password):
    salt, expected = auth.operator_hash.split(":")
    with engine.begin() as c:
        query(c, "LOCK TABLE failures IN EXCLUSIVE MODE")
        query(c, "DELETE FROM failures WHERE at<now()-interval '1 minute'")
        if query(c, "SELECT count(*) FROM failures").scalar() >= 5:
            raise HTTPException(429)
        key = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000)
        if not hmac.compare_digest(key.hex(), expected):
            query(c, "INSERT INTO failures DEFAULT VALUES")
            return False
    return True


app.include_router(paper_router(authenticate), dependencies=[Depends(operator)])
app.include_router(operations_router(authenticate), dependencies=[Depends(operator)])
app.include_router(trial_router(authenticate), dependencies=[Depends(operator)])
app.include_router(real_router(authenticate), dependencies=[Depends(operator)])


@app.post("/login")
def login(body: Credentials, response: Response):
    if not authenticate(body.password):
        response.status_code = 401
        return {"error": "Invalid password"}
    with engine.begin() as c:
        token = secrets.token_urlsafe(32)
        query(c, "DELETE FROM logins WHERE expires<=now()")
        query(c, "INSERT INTO logins VALUES(:key,now()+interval '8 hours')", key=digest(token))
    response.set_cookie("quant_session", token, httponly=True, samesite="strict", max_age=28800)
    return {"ok": True}


@app.post("/logout")
def logout(response: Response, key=Depends(operator)):
    with engine.begin() as c:
        query(c, "DELETE FROM logins WHERE token=:key", key=key)
    response.delete_cookie("quant_session")


@app.post("/runs")
def submit(idempotency_key: UUID = Header(), _=Depends(operator)):
    return {"id": enqueue(str(idempotency_key))}


@app.get("/runs")
def recent(_=Depends(operator)):
    with engine.connect() as c:
        return {"jobs": [dict(j) for j in query(c, "SELECT id,status,created FROM jobs ORDER BY created DESC LIMIT 30").mappings()],
                "online": query(c, "SELECT service FROM heartbeat WHERE at>now()-interval '45 seconds'").scalars().all()}


@app.get("/runs/{uid}")
@app.get("/audit/{uid}")
def detail(uid: UUID, _=Depends(operator)):
    with engine.connect() as c:
        job = query(c, """SELECT j.id,status,created,report,source,added,splits FROM jobs j
            LEFT JOIN imports i ON i.id=j.id LEFT JOIN runs r ON r.id=j.id WHERE j.id=:uid""", uid=uid).mappings().first()
        if not job:
            raise HTTPException(404)
        rows = query(c, "SELECT symbol,day,price,result FROM validation WHERE job=:uid ORDER BY id", uid=uid)
        events = query(c, "SELECT event,at FROM audit WHERE job=:uid ORDER BY id", uid=uid)
        return dict(job, rows=[dict(r) for r in rows.mappings()], events=[dict(e) for e in events.mappings()])
