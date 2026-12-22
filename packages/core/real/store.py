"""Dedicated connection and private schema. Never resolve to the synthetic engine."""
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Literal
import json
import os
from uuid import uuid4

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings,SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from sqlalchemy import text


def query(c,sql,**params):
    return c.execute(text(sql),params)

TABLES=("settings","imports","runs","calls","jobs","books","sessions","audit")
FREE_MODELS=("nvidia/nemotron-3.5-super-vl:free","z-ai/glm-5.3:free")


class Config(BaseSettings):
    model_config=SettingsConfigDict(env_file=".env.real",env_prefix="aiq_",extra="ignore")
    real_url: SecretStr|None=None
    ca_file: str=""
    local_fixture: bool=False
    nse_enabled: bool=False
    provider: Literal["openai","openrouter"]="openai"
    openrouter_key: SecretStr|None=None
    free_model: str=FREE_MODELS[0]
    openai_key: SecretStr|None=None
    model: str="gpt-6.3-astra"
    input_rate: float=Field(0,ge=0,allow_inf_nan=False)
    output_rate: float=Field(0,ge=0,allow_inf_nan=False)
    input_bound: int=Field(0,ge=0,le=272000)
    inbox: str=""

    @property
    def free(self):
        return self.provider=="openrouter"

    @property
    def active_model(self):
        return self.free_model if self.free else self.model

    def ready(self):
        if self.free:
            return bool(not self.local_fixture and self.openrouter_key and
                        self.free_model in FREE_MODELS and self.input_bound>=8192)
        return bool(not self.local_fixture and self.openai_key and self.model and self.input_rate
                    and self.output_rate and self.input_bound>=8192)


def config():
    if os.getenv("AIQ_DISPOSABLE")=="1":
        return Config(_env_file=None,local_fixture=True,nse_enabled=False,inbox="",openai_key=None,
                      provider="openrouter",openrouter_key=None)
    return Config()


def encode(obj):
    return json.dumps(obj,sort_keys=True,default=str,separators=(",",":"),allow_nan=False)


def digest(obj):
    return sha256(obj if isinstance(obj,bytes) else encode(obj).encode()).hexdigest()


def audit(c,event,**details):
    query(c,"INSERT INTO audit(id,event,details) VALUES(:i,:e,:d)",i=uuid4(),e=event,d=encode(details))


def make_db(secret,fixture,ca_file):
    url=make_url(secret).set(drivername="postgresql+psycopg")
    if url.query or not url.host or not url.username or not url.password or not url.database:
        raise ValueError("Use the dedicated connection URI without query parameters")
    if fixture:
        if url.host!="127.0.0.1" or not url.database.startswith("aq_fixture"):
            raise ValueError("Rehearsal requires a dedicated local fixture database")
        ssl={"sslmode":"disable"}
    else:
        if not url.host.endswith((".supabase.co",".pooler.supabase.com")) or url.port not in (5432,None):
            raise ValueError("Use Supabase direct or session mode")
        ssl={"sslmode":"verify-full","sslrootcert":ca_file or "system"}
    return create_engine(url,poolclass=NullPool,hide_parameters=True,
                         connect_args=dict(connect_timeout=6,prepare_threshold=None,**ssl))


@lru_cache(maxsize=2)
def database(secret,fixture,ca_file):
    return make_db(secret.get_secret_value(),fixture,ca_file)


def install(c,fixture=False):
    if query(c,"SELECT to_regnamespace('aq_real') IS NOT NULL OR to_regclass('public.paper_accounts') IS NOT NULL").scalar():
        raise ValueError("Use an empty, separate workspace")
    c.connection.driver_connection.execute(Path(__file__).with_name("001.sql").read_text(encoding="utf8"))
    query(c,"UPDATE settings SET rehearsal=:r",r=fixture)


def verify(c,fixture):
    query(c,"SET LOCAL search_path TO aq_real")
    query(c,"SET LOCAL statement_timeout='25s'")
    if not query(c,"""SELECT current_user='aq_runtime' AND NOT rolsuper AND NOT rolbypassrls
        AND NOT rolcreaterole AND NOT rolcreatedb AND NOT has_schema_privilege('aq_real','CREATE')
        FROM pg_roles WHERE rolname=current_user""").scalar():
        raise ValueError("Use a restricted runtime role")
    tables=query(c,"""SELECT relname FROM pg_class WHERE relnamespace='aq_real'::regnamespace
        AND relkind='r' AND relrowsecurity AND NOT pg_has_role(relowner,'MEMBER')
        AND has_table_privilege(oid,'SELECT') AND NOT has_table_privilege(oid,'DELETE')
        AND NOT EXISTS(SELECT 1 FROM pg_roles r WHERE r.rolname IN ('anon','authenticated')
            AND has_table_privilege(r.oid,pg_class.oid,'SELECT'))""").scalars().all()
    if set(tables)!=set(TABLES) or not query(c,"SELECT version=1 AND rehearsal=:r FROM settings",r=fixture).scalar():
        raise ValueError("Workspace migration, role or isolation check failed")


@contextmanager
def transaction(read=False):
    cfg=config()
    if not cfg.real_url:
        raise ValueError("Configure a dedicated real-data connection first")
    db=database(cfg.real_url,cfg.local_fixture,cfg.ca_file)
    with db.begin() as c:
        if read:
            query(c,"SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        verify(c,cfg.local_fixture)
        yield c


def bootstrap_fixture(url):
    """Called only by the disposable launcher in a new cluster."""
    from secrets import token_hex
    password=token_hex(24)
    owner=create_engine(url,isolation_level="AUTOCOMMIT")
    with owner.connect() as c:
        c.exec_driver_sql("CREATE ROLE aq_runtime LOGIN PASSWORD '"+password+"'")
        c.exec_driver_sql("CREATE DATABASE aq_fixture")
    target=make_url(url).set(database="aq_fixture")
    with create_engine(target).begin() as c:
        install(c,True)
    os.environ.update(AIQ_DISPOSABLE="1",AIQ_REAL_URL=target.set(
        username="aq_runtime",password=password).render_as_string(hide_password=False))
