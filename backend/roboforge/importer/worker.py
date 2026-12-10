"""Background importer: claims import_job rows with FOR UPDATE SKIP LOCKED (design 14 S1).

SKIP LOCKED: a row another worker is holding is skipped instead of waited for, so two workers never take the same
job and never block each other. The worker runs under `nice -n 19` (compose command)."""

from __future__ import annotations

import logging
import os
import socket
import time
import traceback

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..db import get_engine
from ..flags import is_on, load_flags
from ..models import ImportJob
from .config import load_import_config
from .run import import_project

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


def process(session: Session, job: ImportJob) -> None:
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
    for name in names:
        if name not in cfg.projects:
            errors.append({"project": name, "error": "unknown project"})
            continue
        try:
            counts[name] = import_project(session, cfg, cfg.projects[name], force=job.force)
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
    job = session.get(ImportJob, job.id)
    job.counts, job.errors = counts, errors
    job.status = "failed" if errors else "done"
    job.finished = _now(session)
    session.commit()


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
    while True:
        with Session(get_engine()) as session:
            job = claim_one(session, worker)
            if job:
                log.info("job %s kind=%s project=%s force=%s", job.id, job.kind, job.project, job.force)
                process(session, job)
                log.info("job %s -> %s", job.id, session.get(ImportJob, job.id).status)
                continue
        time.sleep(poll_s)
