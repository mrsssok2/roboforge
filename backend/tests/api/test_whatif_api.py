"""S4 What-if API on throwaway repos: A1 (gurdy4 check table) and A3 (humanoid teach1 result.json)."""

import json
from dataclasses import replace

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from repo_fixtures import REPO_ROOT, git, make_project, write
from sqlalchemy import select

from roboforge.importer.config import ProjectCfg, load_import_config
from roboforge.importer.run import import_project
from roboforge.main import app
from roboforge.models import Run, WhatifRun
from roboforge.whatif import api_support

LABEL = "WHAT-IF, not a result"
FIXED = {k: {"pass": True, "value": "ok"} for k in ("record_starts", "listed", "renamed", "unsafe_refused", "deleted")}
TEACH = {
    "thresholds": {
        "reply_timeout_s": 10.0,
        "saved_duration_range_s": [1.6, 2.6],
        "play_min_left_knee_rad": 0.6,
        "play_min_base_dy_m": 0.04,
        "unsafe_refused": True,
        "stop_play_speed_rad_s": 0.05,
        "play_start_timeout_s": 5.0,
        "play_moving_min_leg_speed_rad_s": 0.3,
    },
    "checks": {
        **FIXED,
        "saved": {"pass": False, "value": "Saved 'kick' (2.7 s; trimmed 4.0 s still at the start)."},
        "played": {"pass": True, "value": {"left_knee_max": 1.18, "base_dy": 0.166}},
        "stop_during_play": {"pass": True, "value": {"text_to_motion_s": 0.96, "max_leg_speed_after": 2e-8}},
    },
    "verdict": "FAIL",
}
TEACH_PATH = "docs/results/data/teach1/mock_run3/result.json"


@pytest.fixture
def projects(session, tmp_path):
    g4 = make_project(tmp_path, "gurdy4")
    hu = make_project(tmp_path, "humanoid")
    write(hu, TEACH_PATH, json.dumps(TEACH, indent=1))
    git(hu, "add", "-A")
    git(hu, "commit", "-q", "-m", "teach1")
    cfg = load_import_config(REPO_ROOT / "config/import.yaml")
    cfg = replace(
        cfg, projects={"gurdy4": ProjectCfg("gurdy4", g4, "main"), "humanoid": ProjectCfg("humanoid", hu, "main")}
    )
    for name in cfg.projects:
        import_project(session, cfg, cfg.projects[name])
    session.commit()
    return cfg


@pytest.fixture
def client(projects, flags_on):
    flags_on("whatif_lab")
    return TestClient(app)


def run_id(session, path):
    return session.scalar(select(Run.id).where(Run.name == path))


def test_flag_off(projects):
    c = TestClient(app)
    assert c.get("/api/whatif/adapters").status_code == 409
    assert c.post("/api/whatif", json={"adapter": "A3", "run_id": 1, "thresholds": {}}).status_code == 409


def test_adapters_and_runs_list(client, session):
    a = client.get("/api/whatif/adapters").json()
    assert {x["id"] for x in a["adapters"]} == {"A1", "A3"} and a["label"] == LABEL
    runs = client.get("/api/whatif/runs", params={"adapter": "A3"}).json()
    [r] = runs["runs"]
    assert r["path"] == TEACH_PATH and r["family"] == "teach1" and r["parity_ok"] is True
    a1 = client.get("/api/whatif/runs", params={"adapter": "A1"}).json()["runs"]
    assert [x["project"] for x in a1] == ["gurdy4"] and a1[0]["parity_ok"] is True


def test_a3_whatif_flips_saved_and_is_stored_with_label(client, session):
    rid = run_id(session, TEACH_PATH)
    base = client.get(f"/api/whatif/runs/A3/{rid}").json()
    assert base["label"] == LABEL and base["verdict"] == {"original": "FAIL", "rescored": "FAIL"}
    r = client.post(
        "/api/whatif", json={"adapter": "A3", "run_id": rid, "thresholds": {"saved_duration_range_s": [1.6, 2.8]}}
    )
    assert r.status_code == 201, r.text
    w = r.json()
    assert w["label"] == LABEL and w["verdict"]["rescored"] == "PASS"
    assert [i["key"] for i in w["items"] if i["flipped"]] == ["saved"]
    assert w["source"]["path"] == TEACH_PATH
    stored = session.get(WhatifRun, w["id"])
    assert stored.label == LABEL and stored.parity_ok and stored.family == "teach1"
    assert client.get(f"/api/whatif/{w['id']}").json()["label"] == LABEL


def test_a1_check_row_threshold(client, session):
    rid = run_id(session, "docs/results/2026-11-29_claw.md")
    base = client.get(f"/api/whatif/runs/A1/{rid}").json()
    td = next(i for i in base["items"] if i["name"] == "touchdown_vz_mps")
    assert td["original"] is False and td["status"] == "rescored" and td["source"]["line"] == 8
    w = client.post("/api/whatif", json={"adapter": "A1", "run_id": rid, "thresholds": {td["key"]: 0.5}}).json()
    assert [i["name"] for i in w["items"] if i["flipped"]] == ["touchdown_vz_mps"]


def test_exports_carry_the_label(client, session):
    rid = run_id(session, TEACH_PATH)
    w = client.post("/api/whatif", json={"adapter": "A3", "run_id": rid, "thresholds": {}}).json()
    csv = client.get(f"/api/whatif/{w['id']}/export.csv")
    assert csv.text.splitlines()[0] == f"# {LABEL}" and csv.headers["x-roboforge-label"] == LABEL
    assert "item,status,original,whatif,flipped" in csv.text.splitlines()[1]
    js = client.get(f"/api/whatif/{w['id']}/export.json").json()
    assert next(iter(js)) == "label" and js["label"] == LABEL


def test_bad_requests(client, session):
    rid = run_id(session, TEACH_PATH)
    assert (
        client.post("/api/whatif", json={"adapter": "A3", "run_id": rid, "thresholds": {"nope": 1}}).status_code == 422
    )
    assert client.post("/api/whatif", json={"adapter": "A1", "run_id": rid, "thresholds": {}}).status_code == 404
    assert client.get("/api/whatif/runs", params={"adapter": "A9"}).status_code == 422


def test_parity_failure_refuses(client, session, monkeypatch):
    rules = api_support.load_rules()
    raw = json.loads(json.dumps(rules["teach1"].raw))
    raw["rules"][0]["conds"][0]["cmp"] = "<="  # wrong on purpose: "in" range compared as a number
    from roboforge.whatif.rules import FamilyRules

    monkeypatch.setattr(api_support, "load_rules", lambda: {"teach1": FamilyRules.from_dict("teach1", raw)})
    r = client.post("/api/whatif", json={"adapter": "A3", "run_id": run_id(session, TEACH_PATH), "thresholds": {}})
    assert r.status_code == 409 and "parity failed at saved" in r.json()["detail"]


def test_db_rejects_another_label(session, projects):
    with pytest.raises(sa.exc.IntegrityError):
        session.execute(
            sa.text(
                "insert into whatif_run (adapter, project, path, commit, changed_thresholds, "
                "parity_ok, output, label) values ('A3','p','x','c','{}',true,'{}','a result')"
            )
        )
        session.flush()
    session.rollback()


def test_whatif_survives_reimport(client, session, projects):
    rid = run_id(session, TEACH_PATH)
    w = client.post("/api/whatif", json={"adapter": "A3", "run_id": rid, "thresholds": {}}).json()
    import_project(session, projects, projects.projects["humanoid"], force=True)
    session.commit()
    session.expire_all()
    stored = session.get(WhatifRun, w["id"])
    assert stored is not None and stored.run_id is None and stored.path == TEACH_PATH
