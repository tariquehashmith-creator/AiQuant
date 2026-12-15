from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, text


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str
    mode: Literal["paper"] = "paper"
    model: Literal["fake"] = "fake"


settings = Settings()
engine = create_engine(settings.database_url, pool_pre_ping=True, hide_parameters=True)


def query(conn, sql, **params):
    return conn.execute(text(sql), params)
