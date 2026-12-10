"""Live features: import delta + progress + provenance step (activity_feed), auto-import detection (auto_import),
overview cards/charts (dashboard_charts). Throwaway repos only."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from repo_fixtures import REPO_ROOT, git, make_project, write

from roboforge.importer import worker as worker_mod
from roboforge.importer.config import ProjectCfg, load_import_config
from roboforge.main import app
from roboforge.models import ImportJob


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    repo = make_project(tmp_path, "gurdy4")
    c = load_import_config(REPO_ROOT / "config/import.yaml")
    c = replace(c, projects={"gurdy4": ProjectCfg("gurdy4", repo, "main")})
    monkeypatch.setattr(worker_mod, "load_import_config", lambda: c)
    return c


def run_job(session, **kw):
    session.add(ImportJob(**kw))
    session.commit()
    job = worker_mod.claim_one(session, "t")
    worker_mod.process(session, job, progress_engine=session.get_bind())
    return session.get(ImportJob, job.id)


def test_import_records_delta_progress_and_provenance(session, cfg, flags_on):
    flags_on("importer", "activity_feed")
    first = run_job(session, project="gurdy4")
    assert first.status == "done", first.errors
    c = first.counts["gurdy4"]
    assert c["delta"] == {"results": 5, "incidents": 1, "runs": 2} and c["previous_commit"] is None
    assert c["provenance"]["result_ok"] == c["provenance"]["result_checked"] == 5
    assert first.progress["phase"] == "done" and first.progress["files_done"] == first.progress["files_total"]
    assert first.progress["numbers_checked"] == 8  # 5 results + 2 thresholds + 1 incident

    repo = cfg.projects["gurdy4"].path
    write(
        repo,
        "docs/incidents/incidents.jsonl",
        (repo / "docs/incidents/incidents.jsonl").read_text() + INCIDENT_2 + "\n",
    )
    git(repo, "commit", "-q", "-am", "one more incident")
    second = run_job(session, project="gurdy4")
    d = second.counts["gurdy4"]
    assert d["delta"] == {"results": 0, "incidents": 1, "runs": 0} and d["previous_commit"] == c["commit"]


INCIDENT_2 = '{"id": "INC-0002", "date": "2026-12-01", "symptom": "s", "root_cause": "r", "evidence": "x", "logs": []}'


def test_auto_import_queues_only_changed_projects(session, cfg, flags_on):
    flags_on("importer", "auto_import")
    assert worker_mod.enqueue_changed(session) == ["gurdy4"]  # never imported -> changed
    assert worker_mod.enqueue_changed(session) == []  # already queued: no duplicate
    job = worker_mod.claim_one(session, "t")
    assert job.trigger == "auto"
    worker_mod.process(session, job)
    assert worker_mod.enqueue_changed(session) == []  # HEAD == imported commit
    git(cfg.projects["gurdy4"].path, "commit", "-q", "--allow-empty", "-m", "new commit")
    assert worker_mod.enqueue_changed(session) == ["gurdy4"]


def test_auto_import_off_does_nothing(session, cfg, flags_on):
    flags_on("importer")
    assert worker_mod.enqueue_changed(session) == []


def test_activity_status_overview(session, cfg, flags_on):
    flags_on("importer", "activity_feed", "dashboard_charts", "dashboard")
    run_job(session, project="gurdy4")
    c = TestClient(app)
    feed = c.get("/api/activity").json()["events"]
    assert feed[0]["project"] == "gurdy4" and feed[0]["kind"] == "import"
    assert feed[0]["delta"]["results"] == 5 and "5 new results" in feed[0]["text"]
    st = c.get("/api/status").json()
    assert st["last_update"] is not None and st["running"] is None and st["projects"][0]["name"] == "gurdy4"
    ov = c.get("/api/overview").json()
    assert ov["cards"]["results"] == 5 and ov["cards"]["incidents_own"] == 1
    assert ov["cards"]["runs_by_split"]["heldout"] == 1
    [v] = ov["heldout_verdicts"]
    assert (v["project"], v["passed"], v["total"]) == ("gurdy4", 2, 3) and v["source"]["line"] == 3
    assert sum(b["count"] for b in ov["results_per_week"]) + ov["results_undated"] == 5
    assert ov["incidents_per_week"][0]["count"] == 1 and ov["incidents_undated"] == 0


def test_flags_off(session, cfg):
    c = TestClient(app)
    for url in ("/api/activity", "/api/status", "/api/overview"):
        assert c.get(url).status_code == 409, url


def test_set_label_strips_verdict_and_markdown():
    from roboforge.api.live import set_label

    assert set_label("Held-out v3 (box (-1.7, -0.8), home (0.9, -0.6)): **2 / 3 PASS**") == (
        "Held-out v3 (box (-1.7, -0.8), home (0.9, -0.6))"
    )
    assert set_label("Held-out claw v2: **3 / 3 PASS** (CLAUDE.md rule 1)") == "Held-out claw v2"
    assert set_label("Held-out v6 x3 (box (2.0, 1.8)): **3/3 PASS**") == "Held-out v6 x3 (box (2.0, 1.8))"


def test_activity_text_without_delta_does_not_claim_no_change():
    from roboforge.api.live import _text

    assert "not recorded" in _text("gurdy3", {"commit": "abc"})
    assert _text("gurdy4", {"delta": {"results": 0, "incidents": 0, "runs": 0}, "previous_commit": "a"}) == (
        "gurdy4: no change in results, incidents or runs"
    )
    assert _text("g", {"delta": {"results": 3, "incidents": 1, "runs": 0}, "previous_commit": "a"}) == (
        "g: 3 new results, 1 new incident"
    )
