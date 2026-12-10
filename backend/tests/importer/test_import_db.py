"""Full import path on throwaway repos + the real Postgres test DB."""

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from roboforge.importer import worker as worker_mod
from roboforge.importer.config import ProjectCfg
from roboforge.importer.provenance import check
from roboforge.importer.run import import_project
from roboforge.main import app
from roboforge.models import ImportJob, Incident, Project, Result, Run, SourceFile, Threshold

from .conftest import INCIDENT, git, make_project, tree_digest, write


@pytest.fixture
def one(tmp_path, cfg):
    repo = make_project(tmp_path, "proj")
    c = replace(cfg, projects={"proj": ProjectCfg("proj", repo, "main")})
    return repo, c


def count(s, model, **where):
    q = select(func.count()).select_from(model)
    for k, v in where.items():
        q = q.where(getattr(model, k) == v)
    return s.scalar(q)


def test_import_rows_classes_and_readonly(session, one):
    repo, c = one
    before = tree_digest(repo)
    out = import_project(session, c, c.projects["proj"])
    session.commit()
    assert tree_digest(repo) == before  # nothing written to the project
    paths = {sf.path: sf for sf in session.scalars(select(SourceFile))}
    assert "brain/eval/blind/suite.yaml" not in paths and out["by_class"]["denied"] == 1  # counted, not stored
    held = paths["docs/results/data/vln_blind_v1/episodes/e1.json"]
    assert held.status == "heldout_data" and held.text is None and held.size > 0 and held.last_commit
    assert paths["docs/results/data/run1/console.log"].status == "listed"
    assert paths["docs/results/data/run1/console.log"].text is None
    assert "docs/results/untracked.md" not in paths and "src/code.py" not in paths
    assert count(session, Incident) == 1
    md_run = session.scalar(select(Run).where(Run.kind == "md"))
    assert md_run.split == "heldout" and md_run.verdict == "FAIL" and md_run.date.isoformat() == "2026-11-29"
    assert md_run.date_source == "filename"
    assert count(session, Result, kind="check") == 2 and count(session, Result, kind="verdict") == 1
    js = session.scalar(select(Run).where(Run.kind == "json"))
    assert js.n_results == 2 and js.date_source == "commit"
    assert {t.key for t in session.scalars(select(Threshold))} == {"fall.max_falls", "fall.min_speed"}


def test_reimport_skip_and_force(session, one):
    _, c = one
    import_project(session, c, c.projects["proj"])
    session.commit()
    n = count(session, Result)
    assert import_project(session, c, c.projects["proj"])["skipped"] == "commit unchanged"
    import_project(session, c, c.projects["proj"], force=True)
    session.commit()
    assert count(session, Result) == n and count(session, Project) == 1  # replaced, not duplicated


def test_new_commit_reimports(session, one):
    repo, c = one
    import_project(session, c, c.projects["proj"])
    session.commit()
    write(
        repo,
        "docs/incidents/incidents.jsonl",
        json.dumps(INCIDENT) + "\n" + json.dumps({**INCIDENT, "id": "INC-0002"}) + "\n",
    )
    git(repo, "commit", "-q", "-am", "second")
    out = import_project(session, c, c.projects["proj"])
    session.commit()
    assert "skipped" not in out and count(session, Incident) == 2


def test_fork_rows_marked_inherited(session, tmp_path, cfg):
    parent = make_project(tmp_path, "parent")
    child = make_project(tmp_path, "child")
    write(
        child,
        "docs/incidents/incidents.jsonl",
        json.dumps(INCIDENT) + "\n" + json.dumps({**INCIDENT, "id": "INC-0099"}) + "\n",
    )
    git(child, "commit", "-q", "-am", "child only")
    c = replace(
        cfg,
        projects={
            "parent": ProjectCfg("parent", parent, "main"),
            "child": ProjectCfg("child", child, "main", fork_of="parent"),
        },
    )
    import_project(session, c, c.projects["child"])  # child first: linking must work in either order
    import_project(session, c, c.projects["parent"])
    session.commit()
    pid = session.scalar(select(Project.id).where(Project.name == "child"))
    incs = list(session.scalars(select(Incident).where(Incident.project_id == pid).order_by(Incident.line)))
    assert [i.inherited_from_id is not None for i in incs] == [True, False]
    md = session.scalar(
        select(SourceFile).where(SourceFile.project_id == pid, SourceFile.path == "docs/results/2026-11-29_claw.md")
    )
    jl = session.scalar(
        select(SourceFile).where(SourceFile.project_id == pid, SourceFile.path == "docs/incidents/incidents.jsonl")
    )
    assert md.inherited_from_id is not None and jl.inherited_from_id is None  # changed file is not inherited


def test_provenance_full_then_detects_tampering(session, one):
    _, c = one
    import_project(session, c, c.projects["proj"])
    session.commit()
    res = check(session, c)
    assert res["_total"]["percent"] == 100.0 and res["_total"]["checked"] == 8  # 5 results + 2 thresholds + 1 inc
    session.execute(update(Result).where(Result.kind == "check").values(value_text="999.5"))
    session.commit()
    res = check(session, c)
    assert res["_total"]["result_ok"] == 3 and len(res["proj"]["misses"]) == 2


def test_skip_locked_claims_distinct_jobs(engine):
    with Session(engine) as s:
        s.add_all([ImportJob(project="a"), ImportJob(project="b")])
        s.commit()
    s1, s2 = Session(engine), Session(engine)
    try:
        first = s1.execute(worker_mod.CLAIM, {"worker": "w1"}).scalar_one()  # row lock held, not committed
        second = s2.execute(worker_mod.CLAIM, {"worker": "w2"}).scalar_one()  # must skip the locked row
        assert first != second
    finally:
        s1.rollback()
        s2.rollback()
        s1.close()
        s2.close()


def test_worker_refuses_when_flag_off(session):
    job = ImportJob(project="proj")
    session.add(job)
    session.commit()
    claimed = worker_mod.claim_one(session, "t")
    worker_mod.process(session, claimed)
    assert session.get(ImportJob, job.id).status == "refused"


def test_worker_imports_when_flag_on(session, one, flags_on, monkeypatch):
    _, c = one
    flags_on("importer")
    monkeypatch.setattr(worker_mod, "load_import_config", lambda: c)
    session.add(ImportJob(project=None))
    session.commit()
    worker_mod.process(session, worker_mod.claim_one(session, "t"))
    job = session.scalar(select(ImportJob))
    assert job.status == "done", job.errors
    assert job.counts["proj"]["files_in_tree"] == 8


def test_api_import_flag(engine, flags_on):
    client = TestClient(app)
    assert client.post("/api/import", json={}).status_code == 409
    flags_on("importer")
    r = client.post("/api/import", json={"project": "gurdy4"})
    assert r.status_code == 202 and r.json()["status"] == "queued"
    assert client.post("/api/import", json={"project": "nope"}).status_code == 404
    assert client.get("/api/import/jobs").json()[0]["project"] == "gurdy4"


def test_orphaned_running_jobs_are_failed_on_worker_start(session):
    """RF-INC-0002: a worker restarted mid-job left the job `running` forever."""
    session.add_all(
        [
            ImportJob(kind="embed", status="running", worker="oldhost:1"),
            ImportJob(kind="import", status="queued"),
            ImportJob(kind="import", status="done"),
        ]
    )
    session.commit()
    n = worker_mod.recover_orphans(session, "newhost:1")
    assert n == 1
    jobs = {j.status for j in session.scalars(select(ImportJob))}
    assert jobs == {"failed", "queued", "done"}
    failed = session.scalar(select(ImportJob).where(ImportJob.status == "failed"))
    assert "worker restarted" in failed.errors[-1]["error"] and failed.finished is not None
