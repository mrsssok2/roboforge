"""CLAUDE.md rule 6: scripts/gpu_lock.sh is an identical copy of the shared lock script (GPU_LOCK_VERSION 2)."""

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

PINNED_SHA256 = "26fc41789c968e7a0d72b624e1508f8c50bbf4312ae8819c18f7c34ee8f045eb"  # gurdy4 bcc7e15, 2026-12-09
SIBLINGS = ("gurdy3", "gurdy4", "humanoid", "humanoid2")


def test_copy_matches_pinned_hash(repo):
    data = (repo / "scripts/gpu_lock.sh").read_bytes()
    assert hashlib.sha256(data).hexdigest() == PINNED_SHA256
    assert b"GPU_LOCK_VERSION=2" in data


def test_script_is_valid_bash(repo):
    subprocess.run(["bash", "-n", str(repo / "scripts/gpu_lock.sh")], check=True)


@pytest.mark.parametrize("project", SIBLINGS)
def test_copy_matches_sibling_committed_copy(repo, project):
    """Read-only: `git show HEAD:scripts/gpu_lock.sh` in the sibling repo. Skipped where siblings are absent (CI)."""
    sibling = Path(os.environ.get("ROBOFORGE_PROJECTS_DIR", Path.home() / "projects")) / project
    if not (sibling / ".git").exists():
        pytest.skip(f"{project} not present on this machine")
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    theirs = subprocess.run(
        ["git", "-C", str(sibling), "show", "HEAD:scripts/gpu_lock.sh"], capture_output=True, check=True, env=env
    ).stdout
    assert theirs == (repo / "scripts/gpu_lock.sh").read_bytes(), f"{project}'s committed gpu_lock.sh differs"
