"""S3 incident explorer API (design 14 S3): keyword search, detail with source line, similar (pgvector), timeline,
groups. Inherited copies (humanoid2 = humanoid) are hidden unless asked for and never embedded twice."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, aliased

from ..models import Chunk, Incident, IncidentGroup, IncidentGroupMember, Project, SourceFile
from .dashboard import source_ref
from .deps import get_session, require_flag

router = APIRouter(
    prefix="/api/incidents", tags=["incidents"], dependencies=[Depends(require_flag("incident_explorer"))]
)
DB = Annotated[Session, Depends(get_session)]
STATUSES = ("confirmed", "partial", "not_confirmed", "unstated")


def _doc():
    return func.to_tsvector(
        "english",
        func.concat_ws(" ", Incident.ext_id, Incident.symptom, Incident.root_cause, Incident.robot, Incident.env),
    )


def _brief(i: Incident, p: Project, sf: SourceFile) -> dict:
    return {
        "id": i.id,
        "project": p.name,
        "ext_id": i.ext_id,
        "date": i.date,
        "date_raw": i.date_raw,
        "robot": i.robot,
        "symptom": i.symptom,
        "root_cause": i.root_cause,
        "root_cause_status": i.root_cause_status,
        "inherited": i.inherited_from_id is not None,
        "source": source_ref(p.name, sf, i.line),
    }


def _get(s: Session, incident_id: int) -> tuple[Incident, Project, SourceFile]:
    row = s.execute(
        select(Incident, Project, SourceFile)
        .join(Project, Project.id == Incident.project_id)
        .join(SourceFile, SourceFile.id == Incident.source_file_id)
        .where(Incident.id == incident_id)
    ).first()
    if row is None:
        raise HTTPException(404, f"unknown incident {incident_id}")
    return row


@router.get("")
def search(
    s: DB,
    q: str | None = None,
    project: str | None = None,
    status: str | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    include_inherited: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    cond = []
    if not include_inherited:
        cond.append(Incident.inherited_from_id.is_(None))
    if project:
        cond.append(Project.name == project)
    if status:
        if status not in STATUSES:
            raise HTTPException(422, f"status must be one of {STATUSES}")
        cond.append(Incident.root_cause_status == status)
    if date_from:
        cond.append(Incident.date >= date_from)
    if date_to:
        cond.append(Incident.date <= date_to)
    rank = None
    if q:
        tsq = func.websearch_to_tsquery("english", q)
        cond.append(_doc().op("@@")(tsq))
        rank = func.ts_rank(_doc(), tsq)
    base = (
        select(Incident, Project, SourceFile)
        .join(Project, Project.id == Incident.project_id)
        .join(SourceFile, SourceFile.id == Incident.source_file_id)
        .where(*cond)
    )
    total = s.scalar(select(func.count()).select_from(base.subquery()))
    if rank is not None:
        rows = s.execute(
            base.add_columns(rank.label("rank")).order_by(rank.desc(), Incident.date.desc()).limit(limit).offset(offset)
        ).all()
        items = [{**_brief(i, p, sf), "rank": round(float(r), 4)} for i, p, sf, r in rows]
    else:
        rows = s.execute(
            base.order_by(Incident.date.desc().nulls_last(), Project.name, Incident.line).limit(limit).offset(offset)
        ).all()
        items = [_brief(i, p, sf) for i, p, sf in rows]
    return {"total": total, "items": items, "search": "postgres full text (websearch_to_tsquery)" if q else None}


@router.get("/timeline")
def timeline(s: DB, include_inherited: bool = False) -> dict:
    week = func.date_trunc("week", Incident.date).label("week")
    cond = [Incident.date.is_not(None)] + ([] if include_inherited else [Incident.inherited_from_id.is_(None)])
    rows = s.execute(
        select(week, Project.name, Incident.root_cause_status, func.count())
        .join(Project, Project.id == Incident.project_id)
        .where(*cond)
        .group_by(week, Project.name, Incident.root_cause_status)
        .order_by(week)
    ).all()
    undated = s.scalar(select(func.count()).select_from(Incident).where(Incident.date.is_(None)))
    return {
        "buckets": [{"week": w.date().isoformat(), "project": p, "status": st, "count": n} for w, p, st, n in rows],
        "undated": undated,
    }


@router.get("/groups")
def groups(s: DB) -> dict:
    out = []
    for g in s.scalars(select(IncidentGroup).order_by(IncidentGroup.size.desc(), IncidentGroup.id)):
        members = s.execute(
            select(IncidentGroupMember.score, Incident, Project, SourceFile)
            .join(Incident, Incident.id == IncidentGroupMember.incident_id)
            .join(Project, Project.id == Incident.project_id)
            .join(SourceFile, SourceFile.id == Incident.source_file_id)
            .where(IncidentGroupMember.group_id == g.id)
            .order_by(IncidentGroupMember.score.desc())
        ).all()
        out.append(
            {
                "id": g.id,
                "method": g.method,
                "threshold": g.threshold,
                "model": g.model,
                "size": g.size,
                "projects": g.projects,
                "mean_similarity": round(g.mean_similarity, 4),
                "label": g.label,
                "members": [{**_brief(i, p, sf), "score": round(sc, 4)} for sc, i, p, sf in members],
            }
        )
    return {"groups": out, "note": "unvalidated: no labelled data exists to tune the threshold"}


@router.get("/{incident_id}")
def detail(incident_id: int, s: DB) -> dict:
    i, p, sf = _get(s, incident_id)
    parent = None
    if i.inherited_from_id:
        pi, pp, psf = _get(s, i.inherited_from_id)
        parent = {"id": pi.id, "project": pp.name, "ext_id": pi.ext_id, "source": source_ref(pp.name, psf, pi.line)}
    gid = s.scalar(
        select(IncidentGroupMember.group_id).where(IncidentGroupMember.incident_id == (i.inherited_from_id or i.id))
    )
    return {
        **_brief(i, p, sf),
        "env": i.env,
        "evidence": i.evidence,
        "fix_commits": i.fix_commits,
        "test_added": i.test_added,
        "logs": i.logs,
        "extra": {k: i.raw.get(k) for k in i.extra_keys},
        "inherited_from": parent,
        "group_id": gid,
    }


@router.get("/{incident_id}/similar")
def similar(incident_id: int, s: DB, k: Annotated[int, Query(ge=1, le=20)] = 5) -> dict:
    i, _p, _sf = _get(s, incident_id)
    own_id = i.inherited_from_id or i.id
    vec = s.scalar(select(Chunk.embedding).where(Chunk.incident_id == own_id))
    if vec is None:
        raise HTTPException(409, "no embedding for this incident yet (run the embed job, flag `embeddings`)")
    dist = Chunk.embedding.cosine_distance(vec)
    other = aliased(Incident)
    rows = s.execute(
        select(other, Project, SourceFile, (1 - dist).label("sim"), Chunk.model)
        .join(Chunk, and_(Chunk.incident_id == other.id))
        .join(Project, Project.id == other.project_id)
        .join(SourceFile, SourceFile.id == other.source_file_id)
        .where(other.id != own_id)
        .order_by(dist)
        .limit(k)
    ).all()
    return {
        "incident": incident_id,
        "model": rows[0].model if rows else None,
        "items": [{**_brief(o, p, sf), "similarity": round(float(sim), 4)} for o, p, sf, sim, _m in rows],
    }
