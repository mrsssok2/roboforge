"""Alembic env: the DB URL comes from env vars (roboforge.settings), never from alembic.ini."""

from alembic import context
from sqlalchemy import create_engine

from roboforge.models import Base
from roboforge.settings import get_settings

engine = create_engine(get_settings().db_url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
