"""Throwaway git repos built inside the tests: never the real projects."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from roboforge.importer.config import load_import_config

REPO_ROOT = Path(__file__).resolve().parents[3]


def git(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=env).stdout


def write(repo: Path, rel: str, text: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


INCIDENT = {
    "id": "INC-0001",
    "date": "2026-11-27",
    "robot": "r",
    "symptom": "s",
    "logs": [],
    "root_cause": "rc",
    "evidence": "partial: commit abc",
    "fix_commit": "abc",
    "test_added": "t",
}

RESULT_MD = """# claw_mission: **FAIL** (Gazebo)

## Held-out v3: **2 / 3 PASS**

| check | value | threshold | ok |
|---|---|---|---|
| landing_offset_m | 0.0037 m | 0.02 | yes |
| touchdown_vz_mps | 0.41 m/s | 0.3 | **NO** |
"""


def make_project(root: Path, name: str = "proj") -> Path:
    repo = root / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    write(repo, "docs/incidents/incidents.jsonl", json.dumps(INCIDENT) + "\n")
    write(repo, "docs/results/2026-11-29_claw.md", RESULT_MD)
    write(repo, "docs/results/data/run1/summary.json", '{\n  "tries": 3,\n  "success": 2\n}\n')
    write(repo, "docs/results/data/run1/console.log", "log line\n")
    write(repo, "docs/results/data/vln_blind_v1/episodes/e1.json", '{"secret_goal": 1}\n')  # held-out DATA
    write(repo, "brain/eval/blind/suite.yaml", "answer: 42\n")  # suite definition: DENIED
    write(repo, "docs/walk_thresholds.yaml", "fall:\n  max_falls: 0\n  min_speed: 0.25\n")
    write(repo, "src/code.py", "print('code')\n")  # outside the allowlist
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "first")
    write(repo, "docs/results/untracked.md", "| a | b |\n|---|---|\n| x | 1 |\n")  # never committed
    write(repo, ".gitignore", "")
    return repo


def tree_digest(repo: Path) -> str:
    """Hash of every file (path, bytes, mtime) under the repo, .git included: proves nothing was written."""
    h = hashlib.sha256()
    for p in sorted(repo.rglob("*")):
        if p.is_file():
            st = p.stat()
            h.update(f"{p.relative_to(repo)}|{st.st_size}|{st.st_mtime_ns}".encode())
            h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture
def project(tmp_path):
    return make_project(tmp_path)


@pytest.fixture
def cfg():
    return load_import_config(REPO_ROOT / "config/import.yaml")
