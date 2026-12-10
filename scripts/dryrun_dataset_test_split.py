"""DRY RUN of the dataset_test_split rule for one project: re-import it inside ONE transaction, list every run whose
split would change and why, check that only byte-identical copies of the parent move and that no held-out run
written in the project itself moves, then ROLL BACK. Nothing is written to the DB or to any project.

Usage (backend-test image, same mounts as the test command in CLAUDE.md, flags on for the run only):
  docker run --rm -u $(id -u):$(id -g) --network roboforge_default --env-file .env -v $PWD:/repo \
    -v $HOME/projects:/projects:ro -e ROBOFORGE_PROJECTS_DIR=/projects -e PYTHONPATH=/repo/backend \
    -e ROBOFORGE_CONFIG_DIR=/repo/config -e ROBOFORGE_FLAGS=importer,split_refs,dataset_test_split -w /repo \
    roboforge-backend-test sh -c 'git config --global --add safe.directory "*";
    export DATABASE_URL="postgresql+psycopg://$POSTGRES_USER:$POSTGRES_PASSWORD@db:5432/$POSTGRES_DB";
    nice -n 19 python scripts/dryrun_dataset_test_split.py gurdy3 gurdy2'

Exit code 1 when a run that is NOT a byte-identical copy would change, or a non-copy held-out run would move.
Git use is read-only: `cat-file -e` with GIT_OPTIONAL_LOCKS=0 (does the file's last commit exist in the parent)."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from roboforge.db import get_engine
from roboforge.importer.config import load_import_config
from roboforge.importer.run import import_project
from roboforge.models import Project, Run, SourceFile


def state(s: Session, proj: str) -> dict:
    q = (
        select(
            Run.name,
            Run.split,
            Run.split_source,
            Run.split_reason,
            SourceFile.path,
            SourceFile.blob_sha,
            SourceFile.last_commit,
            SourceFile.last_commit_date,
        )
        .join(SourceFile, SourceFile.id == Run.source_file_id)
        .join(Project, Project.id == Run.project_id)
        .where(Project.name == proj)
    )
    return {r.name: r for r in s.execute(q)}


def in_history(repo, commit: str | None) -> bool:
    if not commit:
        return False
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    return (
        subprocess.run(
            ["git", "-C", str(repo), "cat-file", "-e", f"{commit}^{{commit}}"], env=env, capture_output=True
        ).returncode
        == 0
    )


def main(project: str, parent: str) -> int:
    cfg = load_import_config()
    pcfg = replace(cfg.projects[project], dataset_test_split_copies_of=parent)
    cfg = replace(cfg, projects={**cfg.projects, project: pcfg})
    with Session(get_engine()) as s:
        copies = set(
            s.execute(select(SourceFile.path, SourceFile.blob_sha).join(Project).where(Project.name == parent))
        )
        if not copies:
            print(f"{parent} is not imported: nothing to compare")
            return 1
        before = state(s, project)
        out = import_project(s, cfg, pcfg, force=True)
        after = state(s, project)
        s.rollback()
        rolled_back = {k: v.split for k, v in state(s, project).items()} == {k: v.split for k, v in before.items()}
    print("counts:", out.get("dataset_test_split"))
    print("rolled back:", rolled_back)
    changed = [n for n in before if n in after and before[n].split != after[n].split]
    bad = [n for n in changed if (after[n].path, after[n].blob_sha) not in copies]
    own_held = [
        n for n in before if before[n].split == "heldout" and (before[n].path, before[n].blob_sha) not in copies
    ]
    kept = sum(after.get(n) is not None and after[n].split == "heldout" for n in own_held)
    print(f"runs: {len(before)}  changed: {len(changed)}  changed but NOT a byte-identical {parent} copy: {bad}")
    print(f"held-out runs that are not copies: {len(own_held)}  still held-out: {kept}")
    for n in changed:
        a, b = before[n], after[n]
        print(
            f"\n{n}\n  {a.split} ({a.split_source}) -> {b.split} ({b.split_source})"
            f"\n  last commit {(a.last_commit or '')[:7]} {a.last_commit_date}"
            f" in {parent} history: {in_history(cfg.projects[parent].path, a.last_commit)}"
            f"\n  why: {(b.split_reason or '')[:330]}"
        )
    return 0 if rolled_back and not bad and kept == len(own_held) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
