"""Background importer: claims import_job rows with FOR UPDATE SKIP LOCKED (design 14 S1).

SKIP LOCKED: a row another worker is holding is skipped instead of waited for, so two workers never take the same
job and never block each other. The worker runs under `nice -n 19` (compose command)."""

from __future__ import annotations

import logging
import os
import socket
import time
import traceback

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from ..db import get_engine
from ..flags import is_on, load_flags
from ..models import ImportJob, Project
from .config import load_import_config
from .gitreader import GitReader
from .provenance import check_project
from .run import import_project

AUTO_IMPORT_S = 300  # auto_import: how often each project's HEAD is compared with the imported commit

log = logging.getLogger("roboforge.worker")
CLAIM = text("""
    UPDATE import_job SET status = 'running', started = now(), worker = :worker
    WHERE id = (SELECT id FROM import_job WHERE status = 'queued' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1)
    RETURNING id
""")


def recover_orphans(session: Session, worker: str) -> int:
    """At start: jobs left `running` by another (dead) worker are marked failed, so they never hang forever
    (RF-INC-0002). Assumes ONE worker replica (compose runs one); with several, give each a heartbeat instead."""
    stale = list(session.scalars(select(ImportJob).where(ImportJob.status == "running", ImportJob.worker != worker)))
    for job in stale:
        job.status = "failed"
        job.errors = [*(job.errors or []), {"error": f"worker restarted while running (was {job.worker})"}]
        job.finished = _now(session)
    session.commit()
    return len(stale)


def claim_one(session: Session, worker: str) -> ImportJob | None:
    job_id = session.execute(CLAIM, {"worker": worker}).scalar_one_or_none()
    session.commit()
    return session.get(ImportJob, job_id) if job_id else None


class ProgressWriter:
    """Writes import_job.progress on its OWN connection + commit, so readers see it while the import's own
    transaction is still open. Throttled to one write per 0.5 s (always writes phase changes)."""

    def __init__(self, engine, job_id: int):
        self.engine, self.job_id, self.state, self.last, self.phase = engine, job_id, {}, 0.0, None

    def __call__(self, d: dict) -> None:
        self.state = {**self.state, **d}
        now = time.monotonic()
        if d.get("phase") == self.phase and now - self.last < 0.5:
            return
        self.phase, self.last = d.get("phase"), now
        with self.engine.begin() as conn:
            conn.execute(update(ImportJob).where(ImportJob.id == self.job_id).values(progress=self.state))


def process(session: Session, job: ImportJob, progress_engine=None) -> None:
    flags = load_flags()
    flag = "embeddings" if job.kind == "embed" else "importer"
    if not is_on(flag, flags):
        job.status, job.errors = "refused", [{"error": f"feature flag `{flag}` is off"}]
        job.finished = _now(session)
        session.commit()
        return
    if job.kind == "embed":
        return _process_embed(session, job)
    cfg = load_import_config()
    names = [job.project] if job.project else list(cfg.projects)
    counts, errors = {}, []
    live = is_on("activity_feed", flags)
    prog = ProgressWriter(progress_engine or get_engine(), job.id) if live else None
    checked_total = 0
    for name in names:
        if name not in cfg.projects:
            errors.append({"project": name, "error": "unknown project"})
            continue
        try:
            counts[name] = import_project(session, cfg, cfg.projects[name], force=job.force, progress=prog)
            if live and "skipped" not in counts[name]:
                session.flush()
                base = checked_total
                prog({"phase": "checking numbers", "project": name, "numbers_checked": base})
                project = session.scalar(select(Project).where(Project.name == name))
                prov = check_project(
                    session,
                    project,
                    GitReader(cfg.projects[name].path, cfg),
                    on_progress=lambda n, b=base: prog({"numbers_checked": b + n}),
                )
                n_checked = sum(prov.get(f"{k}_checked", 0) for k in ("result", "threshold", "incident"))
                checked_total += n_checked
                counts[name]["provenance"] = {k: v for k, v in prov.items() if k != "misses"} | {
                    "misses": prov["misses"][:20]
                }
                project.counts = {**project.counts, "provenance": counts[name]["provenance"]}
                prog({"numbers_checked": checked_total})
            if "skipped" not in counts[name] and is_on("embeddings", flags):
                session.add(ImportJob(kind="embed", project=name))  # chunks of this project were just replaced
            session.commit()  # one transaction per project: a failure leaves the previous import of it intact
        except Exception as exc:
            session.rollback()
            errors.append(
                {
                    "project": name,
                    "error": f"{type(exc).__name__}: {exc}"[:2000],
                    "trace": traceback.format_exc()[-2000:],
                }
            )
    if prog:
        prog({"phase": "done", "project": None})
    job = session.get(ImportJob, job.id)
    session.refresh(job)
    job.counts, job.errors = counts, errors
    job.status = "failed" if errors else "done"
    job.finished = _now(session)
    session.commit()


def enqueue_changed(session: Session) -> list[str]:
    """auto_import: queue an import (trigger=auto) for each project whose default-branch HEAD differs from the
    imported commit and that has no queued/running import. Read-only: one `git rev-parse` per project."""
    if not (is_on("auto_import") and is_on("importer")):
        return []
    cfg = load_import_config()
    busy = {
        (j.project, j.status)
        for j in session.scalars(
            select(ImportJob).where(ImportJob.kind == "import", ImportJob.status.in_(("queued", "running")))
        )
    }
    if any(p is None for p, _ in busy):  # an all-projects import is already pending
        return []
    queued = []
    for name, pcfg in cfg.projects.items():
        if any(p == name for p, _ in busy):
            continue
        try:
            head = GitReader(pcfg.path, cfg).resolve(pcfg.branch)
        except Exception as exc:  # a missing repo must not stop the others
            log.warning("auto_import: %s: %s", name, exc)
            continue
        imported = session.scalar(select(Project.import_commit).where(Project.name == name))
        if head != imported:
            session.add(ImportJob(kind="import", project=name, trigger="auto"))
            queued.append(name)
    session.commit()
    return queued


def _process_embed(session: Session, job: ImportJob) -> None:
    from ..embed.jobs import embed_project, get_embedder
    from ..models import Project

    names = [job.project] if job.project else list(session.scalars(select(Project.name).order_by(Project.name)))
    counts, errors = {}, []
    for name in names:
        try:
            counts[name] = embed_project(session, name, get_embedder())
            session.commit()
        except Exception as exc:
            session.rollback()
            errors.append(
                {
                    "project": name,
                    "error": f"{type(exc).__name__}: {exc}"[:2000],
                    "trace": traceback.format_exc()[-2000:],
                }
            )
    job = session.get(ImportJob, job.id)
    job.counts, job.errors = counts, errors
    job.status = "failed" if errors else "done"
    job.finished = _now(session)
    session.commit()


def _now(session: Session):
    return session.execute(select(text("now()"))).scalar_one()


def run_forever(poll_s: float = 5.0) -> None:
    worker = f"{socket.gethostname()}:{os.getpid()}"
    log.info("worker %s started (nice %s)", worker, os.nice(0))
    with Session(get_engine()) as session:
        if n := recover_orphans(session, worker):
            log.warning("marked %d orphaned running job(s) as failed", n)
    next_auto = 0.0
    while True:
        if time.monotonic() >= next_auto:
            next_auto = time.monotonic() + AUTO_IMPORT_S
            with Session(get_engine()) as session:
                if q := enqueue_changed(session):
                    log.info("auto_import: new commit in %s, import queued", ", ".join(q))
        with Session(get_engine()) as session:
            job = claim_one(session, worker)
            if job:
                log.info("job %s kind=%s project=%s force=%s", job.id, job.kind, job.project, job.force)
                process(session, job)
                log.info("job %s -> %s", job.id, session.get(ImportJob, job.id).status)
                continue
        time.sleep(poll_s)
