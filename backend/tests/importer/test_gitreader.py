import pytest

from roboforge.importer.config import PathClass, glob_to_re
from roboforge.importer.gitreader import ALLOWED_SUBCOMMANDS, ForbiddenRead, GitReader

from .conftest import tree_digest


def test_glob():
    assert glob_to_re("docs/results/**/*.md").fullmatch("docs/results/a.md")
    assert glob_to_re("docs/results/**/*.md").fullmatch("docs/results/x/y/a.md")
    assert not glob_to_re("docs/*.md").fullmatch("docs/x/a.md")


def test_classification(cfg):
    c = cfg.classify
    assert c("brain/eval/blind/suite.yaml", 10) is PathClass.DENIED
    assert c("docs/results/data/vln_blind_v1/episodes/e1.json", 10) is PathClass.HELDOUT_DATA
    assert c("docs/results/2026-12-02_redteam_heldout_v2.md", 10) is PathClass.PARSE  # held-out REPORT
    assert c("docs/results/data/run1/console.log", 10) is PathClass.LIST_ONLY
    assert c("docs/results/data/run1/big.json", 3_000_000) is PathClass.LIST_ONLY
    assert c("src/code.py", 10) is PathClass.IGNORED


def test_only_allowlisted_subcommands(project, cfg):
    r = GitReader(project, cfg)
    for bad in ("status", "checkout", "fetch", "gc", "worktree", "show", "reset", "config"):
        assert bad not in ALLOWED_SUBCOMMANDS
        with pytest.raises(ForbiddenRead):
            r._git(bad)


def test_tree_lists_committed_files_only(project, cfg):
    r = GitReader(project, cfg)
    paths = {e.path for e in r.tree(r.resolve("main"))}
    assert "docs/results/2026-11-29_claw.md" in paths
    assert "docs/results/untracked.md" not in paths  # untracked file is unreachable
    assert ".gitignore" not in paths


def test_denied_and_heldout_data_never_read(project, cfg):
    r = GitReader(project, cfg)
    entries = {e.path: e for e in r.tree(r.resolve("main"))}
    for path in (
        "brain/eval/blind/suite.yaml",
        "docs/results/data/vln_blind_v1/episodes/e1.json",
        "docs/results/data/run1/console.log",
        "src/code.py",
    ):
        with pytest.raises(ForbiddenRead):
            r.read(entries[path])
        with pytest.raises(ForbiddenRead):
            r.read_many([entries["docs/results/2026-11-29_claw.md"], entries[path]])
    assert r.reads == []  # a forbidden path in a batch aborts the whole batch before any read


def test_read_many_and_last_commits(project, cfg):
    r = GitReader(project, cfg)
    head = r.resolve("main")
    entries = [e for e in r.tree(head) if cfg.classify(e.path, e.size) is PathClass.PARSE]
    data = r.read_many(entries)
    assert data["docs/results/data/run1/summary.json"].startswith(b'{\n  "tries": 3')
    last = r.last_commits(head, {e.path for e in entries})
    assert set(last) == {e.path for e in entries} and all(v[0] == head for v in last.values())


def test_repo_unchanged_after_reads(project, cfg):
    before = tree_digest(project)
    r = GitReader(project, cfg)
    head = r.resolve("main")
    entries = [e for e in r.tree(head) if cfg.classify(e.path, e.size) is PathClass.PARSE]
    r.read_many(entries)
    r.last_commits(head, {e.path for e in entries})
    r.show_at(head, "docs/results/2026-11-29_claw.md")
    assert tree_digest(project) == before
