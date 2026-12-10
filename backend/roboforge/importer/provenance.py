"""Provenance check (design 14 S1): re-read every source line FROM GIT at the stored commit (not from the DB copy)
and check it still holds what the DB says: results (quote + number token, + threshold token for check rows),
thresholds (quote + token), incidents (line parses to the same id)."""

from __future__ import annotations

import json
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Incident, Project, Result, SourceFile, Threshold
from .config import ImportConfig
from .gitreader import GitReader


def _line(lines: list[str], n: int) -> str | None:
    return lines[n - 1] if 0 < n <= len(lines) else None


def check_project(
    session: Session, project: Project, reader: GitReader, max_misses: int = 200, on_progress=None
) -> dict:
    """on_progress: optional callable(numbers_checked) called every 500 numbers."""
    c: Counter = Counter()

    def tick() -> None:
        n = c["result_checked"] + c["threshold_checked"] + c["incident_checked"]
        if on_progress and n % 500 == 0:
            on_progress(n)

    misses: list[dict] = []
    files = {
        sf.id: sf
        for sf in session.scalars(
            select(SourceFile).where(SourceFile.project_id == project.id, SourceFile.status == "parsed")
        )
    }
    cache: dict[int, list[str]] = {}

    def lines_of(sf_id: int) -> list[str]:
        if sf_id not in cache:
            sf = files[sf_id]
            cache[sf_id] = reader.show_at(sf.import_commit, sf.path).decode("utf-8").splitlines()
        return cache[sf_id]

    def miss(kind: str, row_id: int, sf_id: int, line: int, why: str) -> None:
        c[f"{kind}_miss"] += 1
        if len(misses) < max_misses:
            misses.append({"kind": kind, "id": row_id, "path": files[sf_id].path, "line": line, "why": why})

    for r in session.scalars(select(Result).where(Result.project_id == project.id)):
        c["result_checked"] += 1
        tick()
        src = _line(lines_of(r.source_file_id), r.line)
        if src is None:
            miss("result", r.id, r.source_file_id, r.line, "line out of range")
        elif src[r.quote_col : r.quote_col + len(r.quote)] != r.quote:
            miss("result", r.id, r.source_file_id, r.line, "quote differs from the line in git")
        elif r.value_text not in r.quote:
            miss("result", r.id, r.source_file_id, r.line, f"token {r.value_text!r} not on the line")
        elif r.threshold_text and r.threshold_text not in src:
            miss("result", r.id, r.source_file_id, r.line, f"threshold {r.threshold_text!r} not on the line")
        else:
            c["result_ok"] += 1
    for t in session.scalars(select(Threshold).where(Threshold.project_id == project.id)):
        c["threshold_checked"] += 1
        tick()
        src = _line(lines_of(t.source_file_id), t.line)
        if src is None or src[t.quote_col : t.quote_col + len(t.quote)] != t.quote or t.value_text not in t.quote:
            miss("threshold", t.id, t.source_file_id, t.line, "line / token mismatch")
        else:
            c["threshold_ok"] += 1
    for i in session.scalars(select(Incident).where(Incident.project_id == project.id)):
        c["incident_checked"] += 1
        tick()
        src = _line(lines_of(i.source_file_id), i.line)
        try:
            ok = src is not None and src == i.raw_line and str(json.loads(src)["id"]) == i.ext_id
        except (json.JSONDecodeError, KeyError, TypeError):
            ok = False
        if ok:
            c["incident_ok"] += 1
        else:
            miss("incident", i.id, i.source_file_id, i.line, "line does not parse to the same id")
    return {"commit": project.import_commit, **dict(c), "misses": misses}


KEYS = ("result_checked", "result_ok", "threshold_checked", "threshold_ok", "incident_checked", "incident_ok")


def check(session: Session, cfg: ImportConfig, max_misses: int = 200) -> dict:
    summary: dict = {}
    for project in session.scalars(select(Project).order_by(Project.name)):
        reader = GitReader(cfg.projects[project.name].path, cfg)
        summary[project.name] = check_project(session, project, reader, max_misses)
    tot: Counter = Counter()
    for v in summary.values():
        for k in KEYS:
            tot[k] += v.get(k, 0)
    checked = tot["result_checked"] + tot["threshold_checked"] + tot["incident_checked"]
    ok = tot["result_ok"] + tot["threshold_ok"] + tot["incident_ok"]
    summary["_total"] = {
        **dict(tot),
        "checked": checked,
        "ok": ok,
        "percent": round(100.0 * ok / checked, 4) if checked else None,
    }
    return summary
