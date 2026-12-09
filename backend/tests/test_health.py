"""/api/health: 503 when the DB is unreachable; 200 + pgvector version against a real Postgres (TEST_DATABASE_URL)."""

import os

import pytest
from fastapi.testclient import TestClient

from roboforge import db, settings
from roboforge.main import app


@pytest.fixture
def client_with_url(monkeypatch):
    def make(url):
        monkeypatch.setenv("DATABASE_URL", url)
        settings.get_settings.cache_clear()
        db.get_engine.cache_clear()
        return TestClient(app)

    yield make
    settings.get_settings.cache_clear()
    db.get_engine.cache_clear()


def test_health_degraded_without_db(client_with_url):
    r = client_with_url("postgresql+psycopg://nobody:x@127.0.0.1:1/none").get("/api/health")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded" and body["db"]["ok"] is False
    assert not any(body["flags"].values())


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs TEST_DATABASE_URL (Postgres + pgvector)")
def test_health_ok_with_postgres(client_with_url):
    r = client_with_url(os.environ["TEST_DATABASE_URL"]).get("/api/health")
    assert r.status_code == 200, r.text
    assert r.json()["db"]["pgvector"], "pgvector extension missing: run `alembic upgrade head`"
