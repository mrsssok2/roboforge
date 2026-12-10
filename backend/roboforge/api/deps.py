from collections.abc import Iterator

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..db import get_engine
from ..flags import is_on, load_flags


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as s:
        yield s


def require_flag(name: str):
    def dep() -> None:
        if not is_on(name, load_flags()):
            raise HTTPException(status_code=409, detail=f"feature flag `{name}` is off")

    return dep
