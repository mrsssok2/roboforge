"""S2 read API (design 14 S2). Every number leaves this module with a `source` built by `source_ref`."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Incident, Project, Result, Run, SourceFile
from .deps import get_session, require_flag

router = APIRouter(prefix="/api", tags=["dashboard"], dependencies=[Depends(require_flag("dashboard"))])
DB = Annotated[Session, Depends(get_session)]
SPLITS = ("dev", "heldout", "test_split", "practice", "mixed", "unknown")
REASONS = {
    "heldout_data": "held-out data folder: listed by path + size only, contents never read (decision D1)",
    "listed": "listed only (log / output file or larger than 2 MB): contents not imported",
}


def source_ref(project: str, sf: SourceFile, line: int | None) -> dict:
    """The ONE place a source link is built: project, path, line, commit, and the viewer URL."""
    anchor = f"#L{line}" if line else ""
    url = f"/source/{quote(project)}/{quote(sf.path)}?commit={sf.import_commit}{anchor}"
    return {"project": project, "path": sf.path, "line": line, "commit": sf.import_commit, "url": url}


def _project(s: Session, name: str) -> Project:
    p = s.scalar(select(Project).where(Project.name == name))
    if p is None:
        raise HTTPException(404, f"unknown project {name!r}")
    return p


@router.get("/projects")
def projects(s: DB) -> list[dict]:
    out = []
    for p in s.scalars(select(Project).order_by(Project.name)):
        runs = dict(s.execute(select(Run.split, func.count()).where(Run.project_id == p.id).group_by(Run.split)).all())
        n_res = s.scalar(select(func.count()).select_from(Result).where(Result.project_id == p.id))
        n_inc = s.scalar(select(func.count()).select_from(Incident).where(Incident.project_id == p.id))
        n_own = s.scalar(
            select(func.count())
            .select_from(Incident)
            .where(Incident.project_id == p.id, Incident.inherited_from_id.is_(None))
        )
        ps = p.counts.get("parsers", {})
        out.append(
            {
                "name": p.name,
                "commit": p.import_commit,
                "commit_time": p.commit_time,
                "branch": p.branch,
                "fork_of": p.fork_of,
                "imported_at": p.imported_at,
                "files": {"in_tree": p.counts.get("files_in_tree"), **p.counts.get("by_class", {})},
                "coverage": {
                    "results_md": [ps.get("files_markdown_with_rows", 0), ps.get("files_markdown", 0)],
                    "summary_json": [ps.get("files_summary_json_with_rows", 0), ps.get("files_summary_json", 0)],
                },
                "runs_by_split": runs,
                "results": n_res,
                "incidents": {"all": n_inc, "own": n_own},
            }
        )
    return out


@router.get("/projects/{name}/runs")
def runs(
    name: str,
    s: DB,
    split: str | None = None,
    q: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    p = _project(s, name)
    cond = [Run.project_id == p.id]
    if split:
        if split not in SPLITS:
            raise HTTPException(422, f"split must be one of {SPLITS}")
        cond.append(Run.split == split)
    if q:
        cond.append(Run.name.ilike(f"%{q}%") | Run.title.ilike(f"%{q}%"))
    total = s.scalar(select(func.count()).select_from(Run).where(*cond))
    rows = s.execute(
        select(Run, SourceFile)
        .join(SourceFile, SourceFile.id == Run.source_file_id)
        .where(*cond)
        .order_by(Run.date.desc().nulls_last(), Run.name)
        .limit(limit)
        .offset(offset)
    ).all()
    counts = dict(s.execute(select(Run.split, func.count()).where(Run.project_id == p.id).group_by(Run.split)).all())
    return {
        "project": name,
        "total": total,
        "counts": {k: counts.get(k, 0) for k in SPLITS},
        "items": [_run_json(name, r, sf) for r, sf in rows],
    }


def _run_json(project: str, r: Run, sf: SourceFile) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "title": r.title,
        "kind": r.kind,
        "split": r.split,
        "split_source": r.split_source,
        "split_reason": r.split_reason,
        "date": r.date,
        "date_source": r.date_source,
        "verdict": r.verdict,
        "verdict_source": source_ref(project, sf, r.verdict_line) if r.verdict else None,
        "n_results": r.n_results,
        "truncated": r.truncated,
        "source": source_ref(project, sf, None),
    }


@router.get("/runs/{run_id}")
def run_detail(
    run_id: int,
    s: DB,
    split: str | None = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 500,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    row = s.execute(
        select(Run, SourceFile, Project)
        .join(SourceFile, SourceFile.id == Run.source_file_id)
        .join(Project, Project.id == Run.project_id)
        .where(Run.id == run_id)
    ).first()
    if row is None:
        raise HTTPException(404, f"unknown run {run_id}")
    r, sf, p = row
    cond = [Result.run_id == r.id] + ([Result.split == split] if split else [])
    results = s.scalars(select(Result).where(*cond).order_by(Result.line, Result.id).limit(limit).offset(offset))
    by_split = dict(
        s.execute(select(Result.split, func.count()).where(Result.run_id == r.id).group_by(Result.split)).all()
    )
    return {
        **_run_json(p.name, r, sf),
        "project": p.name,
        "results_by_split": by_split,
        "results": [
            {
                "id": x.id,
                "kind": x.kind,
                "name": x.name,
                "value": x.value,
                "value_text": x.value_text,
                "unit": x.unit,
                "threshold": x.threshold,
                "threshold_text": x.threshold_text,
                "ok": x.ok,
                "comparator": x.comparator,
                "split": x.split,
                "context": x.context,
                "quote": x.quote,
                "source": source_ref(p.name, sf, x.line),
            }
            for x in results
        ],
    }


@router.get("/source/{project}/{path:path}")
def source(project: str, path: str, s: DB) -> dict:
    p = _project(s, project)
    sf = s.scalar(select(SourceFile).where(SourceFile.project_id == p.id, SourceFile.path == path))
    if sf is None:
        raise HTTPException(404, "not an imported file (denied, ignored, or not in the commit)")
    return {
        "project": project,
        "path": sf.path,
        "commit": sf.import_commit,
        "last_commit": sf.last_commit,
        "last_commit_date": sf.last_commit_date,
        "size": sf.size,
        "status": sf.status,
        "n_lines": sf.n_lines,
        "inherited": sf.inherited_from_id is not None,
        "error": sf.error,
        "text": sf.text,
        "reason": REASONS.get(sf.status),
    }
