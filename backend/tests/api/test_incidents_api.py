"""S3 incident explorer API + embed job, on throwaway repos with the hash test embedder (no model download)."""

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from repo_fixtures import REPO_ROOT, git, make_project, write
from sqlalchemy import func, select

from roboforge.embed import jobs as embed_jobs
from roboforge.embed.embedder import HashEmbedder
from roboforge.importer import worker as worker_mod
from roboforge.importer.config import ProjectCfg, load_import_config
from roboforge.importer.run import import_project
from roboforge.main import app
from roboforge.models import Chunk, ImportJob, Incident, IncidentGroup

BASE = {"robot": "r", "logs": [], "evidence": "partial: x", "fix_commit": "abc", "test_added": "t"}
PARENT_INCS = [
    {
        "id": "INC-0001",
        "date": "2026-11-27",
        "symptom": "claw dropped the box at takeoff",
        "root_cause": "box slipped between the claw pads during takeoff",
    },
    {
        "id": "INC-0002",
        "date": "2026-11-28",
        "symptom": "reward ignored half speed walking",
        "root_cause": "PARTIAL: velocity noise from tripod surge dominated the reward",
    },
]
CHILD_EXTRA = {
    "id": "INC-0003",
    "date": "2026-12-03",
    "symptom": "claw lost the box during takeoff climb",
    "root_cause": "box slipped out of the claw pads at takeoff",
}


def jsonl(recs):
    return "".join(json.dumps({**BASE, **r}) + "\n" for r in recs)


@pytest.fixture
def two_projects(session, tmp_path, monkeypatch):
    parent = make_project(tmp_path, "parent")
    write(parent, "docs/incidents/incidents.jsonl", jsonl(PARENT_INCS))
    git(parent, "commit", "-q", "-am", "incidents")
    child = make_project(tmp_path, "child")
    write(child, "docs/incidents/incidents.jsonl", jsonl([*PARENT_INCS, CHILD_EXTRA]))
    git(child, "commit", "-q", "-am", "incidents")
    cfg = load_import_config(REPO_ROOT / "config/import.yaml")
    cfg = replace(
        cfg,
        projects={
            "parent": ProjectCfg("parent", parent, "main"),
            "child": ProjectCfg("child", child, "main", fork_of="parent"),
        },
    )
    for name in ("parent", "child"):
        import_project(session, cfg, cfg.projects[name])
    session.commit()
    monkeypatch.setattr(embed_jobs, "get_embedder", lambda: HashEmbedder())
    for name in ("parent", "child"):
        embed_jobs.embed_project(session, name, HashEmbedder())
    session.commit()
    return cfg


@pytest.fixture
def client(two_projects, flags_on):
    flags_on("incident_explorer")
    return TestClient(app)


def inc_id(session, ext_id, project="parent"):
    from roboforge.models import Project

    return session.scalar(select(Incident.id).join(Project).where(Incident.ext_id == ext_id, Project.name == project))


def test_chunks_skip_inherited(session, two_projects):
    n_inc_chunks = session.scalar(select(func.count()).select_from(Chunk).where(Chunk.kind == "incident"))
    assert n_inc_chunks == 3  # 2 parent + 1 child-only (the child's 2 inherited copies are not embedded again)
    md = session.scalars(select(Chunk).where(Chunk.kind == "md")).all()
    assert md and all(c.embedding is not None and c.model == "hash-test-embedder" for c in md)


def test_flag_off(two_projects):
    c = TestClient(app)
    for url in (
        "/api/incidents",
        "/api/incidents/1",
        "/api/incidents/1/similar",
        "/api/incidents/timeline",
        "/api/incidents/groups",
    ):
        assert c.get(url).status_code == 409, url


def test_search_filters_and_inherited(client, session):
    all_ = client.get("/api/incidents").json()
    assert all_["total"] == 3  # inherited copies hidden by default
    assert client.get("/api/incidents", params={"include_inherited": True}).json()["total"] == 5
    hits = client.get("/api/incidents", params={"q": "claw takeoff"}).json()["items"]
    assert [h["ext_id"] for h in hits][:2] in (["INC-0001", "INC-0003"], ["INC-0003", "INC-0001"])
    assert all("rank" in h for h in hits)
    assert client.get("/api/incidents", params={"status": "partial"}).json()["total"] == 3
    assert client.get("/api/incidents", params={"project": "child"}).json()["total"] == 1
    assert client.get("/api/incidents", params={"from": "2026-12-01"}).json()["total"] == 1


def test_detail_has_source_line(client, session):
    d = client.get(f"/api/incidents/{inc_id(session, 'INC-0002')}").json()
    assert d["root_cause_status"] == "partial" and d["source"]["line"] == 2
    assert d["source"]["path"] == "docs/incidents/incidents.jsonl" and d["source"]["url"].endswith("#L2")
    copy = client.get(f"/api/incidents/{inc_id(session, 'INC-0002', 'child')}").json()
    assert copy["inherited_from"]["project"] == "parent"


def test_similar_crosses_projects_and_skips_self(client, session):
    sim = client.get(f"/api/incidents/{inc_id(session, 'INC-0001')}/similar", params={"k": 2}).json()
    assert sim["items"][0]["ext_id"] == "INC-0003" and sim["items"][0]["project"] == "child"
    assert all(x["ext_id"] != "INC-0001" or x["project"] != "parent" for x in sim["items"])
    assert sim["items"][0]["similarity"] > sim["items"][1]["similarity"]
    # an inherited copy uses its parent's vector
    copy = client.get(f"/api/incidents/{inc_id(session, 'INC-0001', 'child')}/similar", params={"k": 1}).json()
    assert copy["items"][0]["ext_id"] == "INC-0003"


def test_timeline_counts(client):
    t = client.get("/api/incidents/timeline").json()
    assert sum(b["count"] for b in t["buckets"]) == 3
    assert {b["project"] for b in t["buckets"]} == {"parent", "child"}


def test_groups(client, session):
    out = embed_jobs.build_groups(session, threshold=0.3)
    session.commit()
    assert out["groups"] >= 1
    g = client.get("/api/incidents/groups").json()
    assert g["groups"] and g["groups"][0]["method"].startswith("average-linkage")
    members = {m["ext_id"] for m in g["groups"][0]["members"]}
    assert {"INC-0001", "INC-0003"} <= members
    assert session.scalar(select(func.count()).select_from(IncidentGroup)) == out["groups"]


def test_embed_job_via_worker(session, two_projects, flags_on):
    flags_on("embeddings")
    session.add(ImportJob(kind="embed", project="parent"))
    session.commit()
    worker_mod.process(session, worker_mod.claim_one(session, "t"))
    job = session.scalar(select(ImportJob).order_by(ImportJob.id.desc()))
    assert job.status == "done", job.errors
    assert job.counts["parent"]["by_kind"]["incident"] == 2


def test_embed_job_refused_when_flag_off(session, two_projects):
    session.add(ImportJob(kind="embed", project="parent"))
    session.commit()
    worker_mod.process(session, worker_mod.claim_one(session, "t"))
    assert session.scalar(select(ImportJob).order_by(ImportJob.id.desc())).status == "refused"
