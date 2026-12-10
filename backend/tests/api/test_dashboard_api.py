"""S2 read API: flag gate, provenance on every number, held-out data metadata only."""

from dataclasses import replace
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient
from repo_fixtures import REPO_ROOT, make_project
from sqlalchemy import select

from roboforge.importer.config import ProjectCfg, load_import_config
from roboforge.importer.run import import_project
from roboforge.main import app
from roboforge.models import SourceFile


@pytest.fixture
def imported(session, tmp_path):
    repo = make_project(tmp_path, "proj")
    cfg = load_import_config(REPO_ROOT / "config/import.yaml")
    cfg = replace(cfg, projects={"proj": ProjectCfg("proj", repo, "main")})
    import_project(session, cfg, cfg.projects["proj"])
    session.commit()
    return session


@pytest.fixture
def client(imported, flags_on):
    flags_on("dashboard")
    return TestClient(app)


def check_source(session, src: dict) -> None:
    """The source points at a stored file, at its commit, and the line exists."""
    sf = session.scalar(select(SourceFile).where(SourceFile.path == src["path"]))
    assert sf is not None and sf.import_commit == src["commit"]
    assert 1 <= src["line"] <= sf.n_lines
    assert (
        src["url"] == f"/source/{src['project']}/{src['path']}?commit={src['commit']}#L{src['line']}"
        or unquote(src["url"]) == f"/source/{src['project']}/{src['path']}?commit={src['commit']}#L{src['line']}"
    )


def test_flag_off_returns_409(imported):
    c = TestClient(app)
    for url in ("/api/projects", "/api/projects/proj/runs", "/api/runs/1", "/api/source/proj/docs/x.md"):
        assert c.get(url).status_code == 409, url


def test_projects_overview(client):
    [p] = client.get("/api/projects").json()
    assert p["name"] == "proj" and len(p["commit"]) == 40
    assert p["files"]["denied"] == 1 and p["files"]["heldout_data"] == 1
    assert p["runs_by_split"] == {"heldout": 1, "unknown": 1}
    assert p["incidents"] == {"all": 1, "own": 1} and p["results"] == 5


def test_runs_by_split_and_every_number_has_a_source(client, imported):
    runs = client.get("/api/projects/proj/runs").json()
    assert {r["split"] for r in runs["items"]} == {"heldout", "unknown"} and runs["total"] == 2
    assert client.get("/api/projects/proj/runs", params={"split": "heldout"}).json()["total"] == 1
    assert client.get("/api/projects/nope/runs").status_code == 404
    unknown = next(r for r in runs["items"] if r["split"] == "unknown")
    assert unknown["split_source"] == "none" and unknown["split_reason"].startswith("no split stated")
    for r in runs["items"]:
        detail = client.get(f"/api/runs/{r['id']}").json()
        assert detail["results"], r
        for res in detail["results"]:
            check_source(imported, res["source"])
            assert res["value_text"] in res["quote"]
        if detail["verdict"]:
            check_source(imported, detail["verdict_source"])
    assert client.get("/api/runs/999999").status_code == 404


def test_source_text_and_metadata_only(client):
    md = client.get("/api/source/proj/docs/results/2026-11-29_claw.md").json()
    assert md["text"].startswith("# claw_mission") and md["status"] == "parsed" and len(md["commit"]) == 40
    held = client.get("/api/source/proj/docs/results/data/vln_blind_v1/episodes/e1.json").json()
    assert held["text"] is None and held["status"] == "heldout_data" and "held-out" in held["reason"]
    log = client.get("/api/source/proj/docs/results/data/run1/console.log").json()
    assert log["text"] is None and log["status"] == "listed"
    assert client.get("/api/source/proj/brain/eval/blind/suite.yaml").status_code == 404  # denied: not stored
