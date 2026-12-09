from functools import lru_cache

from sqlalchemy import Engine, create_engine

from .settings import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().db_url, pool_pre_ping=True, connect_args=_connect_args())


def _connect_args() -> dict:
    url = get_settings().db_url
    return {"connect_timeout": 3} if url.startswith("postgresql") else {}
