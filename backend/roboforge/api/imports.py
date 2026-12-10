"""POST /api/import (enqueue; the worker does the work), GET /api/import/jobs."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..importer.config import default_config
from ..models import ImportJob
from .deps import get_session, require_flag

router = APIRouter(prefix="/api/import", tags=["import"])
DB = Annotated[Session, Depends(get_session)]


class ImportRequest(BaseModel):
    project: str | None = None
    force: bool = False


def job_json(j: ImportJob) -> dict:
    return {
        "id": j.id,
        "kind": j.kind,
        "project": j.project,
        "force": j.force,
        "status": j.status,
        "created": j.created,
        "started": j.started,
        "finished": j.finished,
        "worker": j.worker,
        "counts": j.counts,
        "errors": j.errors,
        "trigger": j.trigger,
        "progress": j.progress,
    }


@router.post("", status_code=202, dependencies=[Depends(require_flag("importer"))])
def enqueue(req: ImportRequest, s: DB) -> dict:
    if req.project and req.project not in default_config().projects:
        raise HTTPException(status_code=404, detail=f"unknown project {req.project!r}")
    job = ImportJob(project=req.project, force=req.force)
    s.add(job)
    s.commit()
    return job_json(job)


@router.get("/jobs")
def jobs(s: DB, limit: int = 20) -> list[dict]:
    return [job_json(j) for j in s.scalars(select(ImportJob).order_by(ImportJob.id.desc()).limit(min(limit, 200)))]


embed_router = APIRouter(prefix="/api/embed", tags=["embed"])


class EmbedRequest(BaseModel):
    project: str | None = None


@embed_router.post("", status_code=202, dependencies=[Depends(require_flag("embeddings"))])
def enqueue_embed(req: EmbedRequest, s: DB) -> dict:
    if req.project and req.project not in default_config().projects:
        raise HTTPException(status_code=404, detail=f"unknown project {req.project!r}")
    job = ImportJob(kind="embed", project=req.project)
    s.add(job)
    s.commit()
    return job_json(job)
