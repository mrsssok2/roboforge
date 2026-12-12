"""DB fixtures: a separate `roboforge_test` database (never the real one), migrated with alembic."""

import os
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from roboforge import db, settings

BACKEND = Path(__file__).resolve().parents[1]
TABLES = (
    "llm_output, whatif_run, incident_group_member, incident_group, chunk, import_job, incident, threshold, result, "
    "run, source_file, project"
)


@pytest.fixture(scope="session")
def test_db_url():
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        pytest.skip("needs TEST_DATABASE_URL (Postgres + pgvector)")
    url = make_url(base)
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS roboforge_test WITH (FORCE)"))
        c.execute(text("CREATE DATABASE roboforge_test"))
    admin.dispose()
    test_url = url.set(database="roboforge_test").render_as_string(hide_password=False)
    subprocess.run(
        ["alembic", "upgrade", "head"],
        cwd=BACKEND,
        check=True,
        capture_output=True,
        env={**os.environ, "DATABASE_URL": test_url},
    )
    return test_url


@pytest.fixture
def engine(test_db_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    settings.get_settings.cache_clear()
    db.get_engine.cache_clear()
    eng = db.get_engine()
    with eng.begin() as c:
        c.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    yield eng
    settings.get_settings.cache_clear()
    db.get_engine.cache_clear()


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture
def flags_on(monkeypatch):
    def turn_on(*names):
        monkeypatch.setenv("ROBOFORGE_FLAGS", ",".join(names))
        settings.get_settings.cache_clear()

    yield turn_on
    settings.get_settings.cache_clear()
