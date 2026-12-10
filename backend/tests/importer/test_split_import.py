"""Import-level split fix: flag split_refs applies preamble/link/inherited statements and records WHY."""

from dataclasses import replace

from repo_fixtures import REPO_ROOT, git, make_project, write
from sqlalchemy import select

from roboforge.importer.config import ProjectCfg, load_import_config
from roboforge.importer.run import import_project
from roboforge.models import Project, Result, Run

README = """# Proj
### RL, DEV
| What | Source |
|---|---|
| walk | [walk](docs/results/data/walk/result.json) |
### Copy-me
| legs | [legs](docs/results/data/legs/result.json) |
"""
ROUND3 = "# Round 3\n\nDEV only; no held-out.\n\n## Numbers\n| a | b |\n|---|---|\n| x | 1.5 |\n"


def setup(tmp_path):
    parent = make_project(tmp_path, "parent")
    write(parent, "README.md", README)
    write(parent, "docs/results/data/walk/result.json", '{\n "speed": 0.3\n}\n')
    write(parent, "docs/results/data/legs/result.json", '{\n "lift": 2\n}\n')
    write(parent, "docs/results/stage2_round3.md", ROUND3)
    git(parent, "add", "-A")
    git(parent, "commit", "-q", "-m", "x")
    child = tmp_path / "child"
    git(tmp_path, "clone", "-q", str(parent), str(child))
    git(child, "rm", "-q", "README.md")  # like humanoid2: its own README does not link the inherited files
    git(child, "commit", "-q", "-m", "own readme")
    cfg = load_import_config(REPO_ROOT / "config/import.yaml")
    return replace(
        cfg,
        projects={
            "parent": ProjectCfg("parent", parent, "main"),
            "child": ProjectCfg("child", child, "main", fork_of="parent"),
        },
    )


def runs(session, project):
    return {r.name: r for r in session.scalars(select(Run).join(Project).where(Project.name == project))}


def test_flag_off_keeps_old_behaviour_but_records_why(session, tmp_path):
    cfg = setup(tmp_path)
    import_project(session, cfg, cfg.projects["parent"])
    r = runs(session, "parent")
    walk = r["docs/results/data/walk/result.json"]
    assert walk.split == "unknown" and walk.split_source == "none" and "no split" in walk.split_reason
    assert r["docs/results/2026-11-29_claw.md"].split == "heldout"
    assert r["docs/results/2026-11-29_claw.md"].split_source == "heading"


def test_flag_on_uses_committed_statements(session, tmp_path, flags_on):
    flags_on("split_refs")
    cfg = setup(tmp_path)
    for n in ("parent", "child"):
        import_project(session, cfg, cfg.projects[n])
    session.commit()
    r = runs(session, "parent")
    walk = r["docs/results/data/walk/result.json"]
    assert (walk.split, walk.split_source) == ("dev", "link")
    assert "README.md:5" in walk.split_reason and "RL, DEV" in walk.split_reason
    legs = r["docs/results/data/legs/result.json"]
    assert legs.split == "unknown" and "README.md:7" in legs.split_reason and "no DEV" in legs.split_reason
    r3 = r["docs/results/stage2_round3.md"]
    assert (r3.split, r3.split_source) == ("dev", "preamble") and "line 3" in r3.split_reason
    assert {x.split for x in session.scalars(select(Result).where(Result.run_id == r3.id))} == {"dev"}
    c = runs(session, "child")["docs/results/data/walk/result.json"]
    assert (c.split, c.split_source) == ("dev", "inherited") and "parent" in c.split_reason
