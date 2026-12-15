import csv
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from packages.core.db import engine, query
from packages.core.market import coverage, store

router = APIRouter(prefix="/market")


class Provider(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    terms: str = Field(min_length=1, max_length=500)
    retention: str = Field(min_length=1, max_length=200)
    cost: str = Field(min_length=1, max_length=100)
    refresh: str = Field(min_length=1, max_length=100)
    automation: bool
    third_party_ai: bool
    storage_permitted: bool


class Upload(BaseModel):
    content: str = Field(min_length=1, max_length=500000)
    provider: Provider


@router.get("/sample")
def sample():
    return Response(Path("fixtures/market.csv").read_bytes(), media_type="text/csv",
                    headers={"Content-Disposition":"attachment; filename=market.csv"})


@router.post("")
def upload(body: Upload):
    if not body.provider.storage_permitted:
        raise HTTPException(403, "Permission to store the snapshot is required")
    if len(body.content.encode("utf-8")) > 500000 or "\x00" in body.content:
        raise HTTPException(422, "Expected UTF-8 CSV up to 500 KB without null bytes")
    try:
        with engine.begin() as c:
            return {"id": store(c,body.content.encode("utf-8"),body.provider.model_dump())}
    except (ValueError, csv.Error) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("")
def history():
    with engine.connect() as c:
        return [dict(r) for r in query(c, """SELECT id,provider->>'name' AS name,ingested_at
            FROM market_imports ORDER BY ingested_at DESC""").mappings()]


@router.get("/{uid}")
def read(uid: UUID, cutoff: datetime | None = None, historical: bool = False):
    if cutoff and cutoff.tzinfo is None:
        raise HTTPException(422, "Cutoff requires a timezone")
    try:
        with engine.connect() as c:
            result = coverage(c,uid,cutoff or datetime.now(timezone.utc),historical)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    if result is None:
        raise HTTPException(404)
    return result
