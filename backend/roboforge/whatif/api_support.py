"""DB side of the What-if Lab: find the runs each adapter can take and re-score one (reads DB copies only)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Project, Result, Run, SourceFile
from .core import LABEL, rescore_checks, rescore_result_json
from .rules import load_rules

A1_PROJECTS = ("gurdy4",)
ADAPTERS = {
    "A1": {
        "id": "A1",
        "name": "gurdy4 check tables",
        "what": "value vs threshold per check row; comparator inferred at import from the original ok column "
        "(so parity here is a consistency check); value == threshold rows are not re-scorable",
    },
    "A3": {
        "id": "A3",
        "name": "humanoid result.json",
        "what": "per-check rules (config/whatif.yaml) against the run's own thresholds block; families with "
        "rules: {families}",
    },
}


class NotForAdapter(LookupError):
    pass


@dataclass
class Target:
    run: Run
    project: Project
    sf: SourceFile
    family: str | None


def adapters() -> list[dict]:
    fam = ", ".join(sorted(load_rules()))
    return [{**a, "what": a["what"].format(families=fam)} for a in ADAPTERS.values()]


def _rows(s: Session, kind: str):
    return s.execute(
        select(Run, Project, SourceFile)
        .join(Project, Project.id == Run.project_id)
        .join(SourceFile, SourceFile.id == Run.source_file_id)
        .where(Run.kind == kind)
        .order_by(Project.name, Run.name)
    ).all()


def candidates(s: Session, adapter: str) -> list[Target]:
    if adapter == "A1":
        with_checks = set(s.scalars(select(Result.run_id).where(Result.kind == "check").distinct()))
        return [Target(r, p, sf, None) for r, p, sf in _rows(s, "md") if p.name in A1_PROJECTS and r.id in with_checks]
    rules = load_rules()
    out = []
    for r, p, sf in _rows(s, "json"):
        for name, fam in rules.items():
            if fam.project == p.name and fam.path.fullmatch(sf.path) and sf.text:
                out.append(Target(r, p, sf, name))
    return out


def target(s: Session, adapter: str, run_id: int) -> Target:
    for t in candidates(s, adapter):
        if t.run.id == run_id:
            return t
    raise NotForAdapter(f"run {run_id} is not a run adapter {adapter} can re-score")


def rescore(s: Session, adapter: str, t: Target, overrides: dict) -> dict:
    from ..api.dashboard import source_ref  # the one place source links are built

    if adapter == "A1":
        results = list(
            s.scalars(
                select(Result).where(Result.run_id == t.run.id, Result.kind == "check").order_by(Result.line, Result.id)
            )
        )
        rows = [
            {
                "key": str(r.id),
                "name": r.name,
                "value": r.value,
                "threshold": r.threshold,
                "ok": r.ok,
                "comparator": r.comparator,
            }
            for r in results
        ]
        out = rescore_checks(rows, t.run.verdict if t.run.verdict in ("PASS", "FAIL") else None, overrides)
        lines = {str(r.id): r.line for r in results}
        for i in out["items"]:
            i["source"] = source_ref(t.project.name, t.sf, lines[i["key"]])
        if t.run.verdict not in ("PASS", "FAIL"):
            out["verdict"]["note"] = f"original run verdict {t.run.verdict!r} is not PASS/FAIL: not compared"
    else:
        out = rescore_result_json(t.sf.text, load_rules()[t.family], overrides)
    out["adapter"] = adapter
    out["run"] = {"id": t.run.id, "title": t.run.title, "split": t.run.split}
    out["source"] = source_ref(t.project.name, t.sf, None)
    assert out["label"] == LABEL
    return out
