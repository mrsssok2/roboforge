"""Live, read-only views (flags activity_feed, dashboard_charts): activity feed, status + import progress, overview
cards and chart data. Every number comes from the DB rows the importer wrote; nothing is estimated."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..flags import is_on, load_flags
from ..models import ImportJob, Incident, Project, Result, Run, SourceFile
from .dashboard import source_ref
from .deps import get_session, require_flag

DB = Annotated[Session, Depends(get_session)]
activity_router = APIRouter(prefix="/api", tags=["live"], dependencies=[Depends(require_flag("activity_feed"))])
overview_router = APIRouter(prefix="/api", tags=["live"], dependencies=[Depends(require_flag("dashboard_charts"))])
VERDICT = re.compile(r"(\d+)\s*/\s*(\d+)\s*PASS", re.I)
_VERDICT_TAIL = re.compile(r"[:\s]*\**\s*\d+\s*/\s*\d+\s*PASS.*$", re.I | re.S)


def set_label(heading: str) -> str:
    """'Held-out v3 (box ...): **2 / 3 PASS** (`results/...`)' -> 'Held-out v3 (box ...)' (markdown removed)."""
    return _VERDICT_TAIL.sub("", heading).replace("**", "").replace("`", "").strip()


def _plural(n: int, word: str) -> str:
    return f"{n} new {word}{'' if n == 1 else 's'}"


def _text(project: str, c: dict) -> str:
    if "delta" not in c:  # imported before deltas were recorded: say so, never claim "no change"
        return f"{project}: imported (change vs the previous import not recorded for this older job)"
    d = c["delta"]
    parts = [
        _plural(d[k], w)
        for k, w in (("results", "result"), ("incidents", "incident"), ("runs", "run"))
        if d.get(k, 0) > 0
    ]
    gone = [f"{-d[k]} {k} fewer" for k in ("results", "incidents", "runs") if d.get(k, 0) < 0]
    what = ", ".join(parts + gone) or "no change in results, incidents or runs"
    first = "first import: " if c.get("previous_commit") is None and "delta" in c else ""
    return f"{project}: {first}{what}"


@activity_router.get("/activity")
def activity(s: DB, limit: Annotated[int, Query(ge=1, le=200)] = 30) -> dict:
    events = []
    jobs = s.scalars(
        select(ImportJob).where(ImportJob.status == "done").order_by(ImportJob.finished.desc()).limit(limit * 2)
    )
    for j in jobs:
        for project, c in (j.counts or {}).items():
            if not isinstance(c, dict) or "skipped" in c:
                continue
            if j.kind == "embed":
                events.append(
                    {
                        "time": j.finished,
                        "job": j.id,
                        "kind": "embed",
                        "project": project,
                        "trigger": j.trigger,
                        "text": f"{project}: {c.get('chunks', 0)} text pieces embedded",
                    }
                )
                continue
            prov = c.get("provenance") or {}
            checked = sum(prov.get(f"{k}_checked", 0) for k in ("result", "threshold", "incident"))
            ok = sum(prov.get(f"{k}_ok", 0) for k in ("result", "threshold", "incident"))
            events.append(
                {
                    "time": j.finished,
                    "job": j.id,
                    "kind": "import",
                    "project": project,
                    "trigger": j.trigger,
                    "commit": c.get("commit"),
                    "previous_commit": c.get("previous_commit"),
                    "delta": c.get("delta"),
                    "numbers_checked": checked or None,
                    "numbers_ok": ok or None,
                    "text": _text(project, c),
                }
            )
    return {"events": events[:limit]}


@activity_router.get("/status")
def status(s: DB) -> dict:
    last = s.scalar(select(func.max(ImportJob.finished)).where(ImportJob.status == "done", ImportJob.kind == "import"))
    projects = [
        {"name": p.name, "commit": p.import_commit, "imported_at": p.imported_at}
        for p in s.scalars(select(Project).order_by(Project.name))
    ]
    proj_last = max((p["imported_at"] for p in projects), default=None)
    running = s.scalar(select(ImportJob).where(ImportJob.status == "running").order_by(ImportJob.id))
    queued = s.scalar(select(func.count()).select_from(ImportJob).where(ImportJob.status == "queued"))
    return {
        "now": datetime.now(UTC),
        "last_update": last or proj_last,
        "projects": projects,
        "auto_import": is_on("auto_import", load_flags()),
        "auto_import_every_s": 300,
        "queued": queued,
        "running": None
        if running is None
        else {
            "id": running.id,
            "kind": running.kind,
            "project": running.project,
            "trigger": running.trigger,
            "started": running.started,
            "progress": running.progress,
        },
    }


@overview_router.get("/overview")
def overview(s: DB) -> dict:
    runs_by_split = dict(s.execute(select(Run.split, func.count()).group_by(Run.split)).all())
    week_r = func.date_trunc("week", Run.date).label("week")
    rpw = s.execute(
        select(week_r, Project.name, func.count(Result.id))
        .join(Run, Run.id == Result.run_id)
        .join(Project, Project.id == Result.project_id)
        .where(Run.date.is_not(None))
        .group_by(week_r, Project.name)
        .order_by(week_r)
    ).all()
    undated = s.scalar(select(func.count(Result.id)).join(Run, Run.id == Result.run_id).where(Run.date.is_(None)))
    week_i = func.date_trunc("week", Incident.date).label("week")
    ipw = s.execute(
        select(week_i, Project.name, func.count())
        .join(Project, Project.id == Incident.project_id)
        .where(Incident.date.is_not(None), Incident.inherited_from_id.is_(None))
        .group_by(week_i, Project.name)
        .order_by(week_i)
    ).all()
    incidents_undated = s.scalar(
        select(func.count()).select_from(Incident).where(Incident.date.is_(None), Incident.inherited_from_id.is_(None))
    )
    verdicts = []
    rows = s.execute(
        select(Result, Run, Project, SourceFile)
        .join(Run, Run.id == Result.run_id)
        .join(Project, Project.id == Result.project_id)
        .join(SourceFile, SourceFile.id == Result.source_file_id)
        .where(Result.kind == "verdict", Result.split == "heldout")
        .order_by(Run.date, Result.line)
    ).all()
    for r, run, p, sf in rows:
        m = VERDICT.search(r.quote or "")
        if not m:
            continue
        label = set_label((r.context or "").split(" > ")[-1])
        verdicts.append(
            {
                "project": p.name,
                "run_id": run.id,
                "date": run.date,
                "set": label[:80] or run.title,
                "passed": int(m.group(1)),
                "total": int(m.group(2)),
                "source": source_ref(p.name, sf, r.line),
            }
        )
    return {
        "cards": {
            "results": s.scalar(select(func.count()).select_from(Result)),
            "incidents_own": s.scalar(
                select(func.count()).select_from(Incident).where(Incident.inherited_from_id.is_(None))
            ),
            "runs": sum(runs_by_split.values()),
            "runs_by_split": runs_by_split,
            "projects": s.scalar(select(func.count()).select_from(Project)),
        },
        "results_per_week": [{"week": w.date().isoformat(), "project": p, "count": n} for w, p, n in rpw],
        "results_undated": undated,
        "incidents_undated": incidents_undated,
        "incidents_per_week": [{"week": w.date().isoformat(), "project": p, "count": n} for w, p, n in ipw],
        "heldout_verdicts": verdicts,
        "heldout_note": "held-out headline verdicts written as 'a / b PASS' in a held-out section; projects without "
        "such lines have no machine-readable held-out pass rate here",
    }
