"""docs/incidents/incidents.jsonl -> normalised incidents. Root-cause status ONLY from the project's own labels."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date

PREFIX = re.compile(r"^\s*(NOT CONFIRMED|PARTIAL|UNKNOWN)\b", re.I)


@dataclass
class ParsedIncident:
    ext_id: str
    line: int
    raw_line: str
    raw: dict
    date: date | None
    date_raw: str
    robot: str | None
    env: str | None
    symptom: str
    root_cause: str
    root_cause_status: str  # confirmed | partial | not_confirmed | unstated
    evidence: list[dict]
    fix_commits: list[str]
    test_added: str | None
    logs: list[str]
    extra_keys: list[str] = field(default_factory=list)


CORE = {
    "id",
    "date",
    "robot",
    "env",
    "symptom",
    "logs",
    "root_cause",
    "evidence",
    "evidence_status",
    "fix_commit",
    "test_added",
    "source",
}


def _date(raw: str) -> date | None:
    """Leading ISO date of `2026-11-27` / `2026-11-27T07:49Z`; anything else -> None (raw text is kept)."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})", raw or "")
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(1))
    except ValueError:
        return None


def _status(rec: dict) -> str:
    rc = str(rec.get("root_cause") or "")
    m = PREFIX.match(rc)
    if m:
        return {"not confirmed": "not_confirmed", "partial": "partial", "unknown": "not_confirmed"}[m.group(1).lower()]
    es = rec.get("evidence_status")
    ev = rec.get("evidence")
    label = es if es is not None else ev.get("status") if isinstance(ev, dict) else None
    if label is None and isinstance(ev, str) and re.match(r"\s*partial\b", ev, re.I):
        label = "partial"
    label = str(label).lower() if label is not None else None
    if label in {"full", "complete", "confirmed"}:
        return "confirmed"
    if label == "partial":
        return "partial"
    return "unstated"


def _evidence(ev) -> list[dict]:
    if isinstance(ev, list):
        return [e if isinstance(e, dict) else {"text": str(e)} for e in ev]
    if isinstance(ev, dict):
        return [{"text": str(x)} for x in ev.get("lines", [])] or [{"text": json.dumps(ev)}]
    if isinstance(ev, str):
        return [{"text": ev}]
    return []


def _fix(fc) -> list[str]:
    if fc is None:
        return []
    if isinstance(fc, list):
        return [str(x) for x in fc]
    return [str(fc)]


def parse_incidents(text: str) -> tuple[list[ParsedIncident], list[tuple[int, str]]]:
    """-> (incidents, errors[(line, message)]). A bad line is reported, never silently dropped."""
    out, errors = [], []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append((n, f"bad JSON: {e.msg}"))
            continue
        if not isinstance(rec, dict) or "id" not in rec:
            errors.append((n, "record without id"))
            continue
        logs = rec.get("logs") or []
        out.append(
            ParsedIncident(
                ext_id=str(rec["id"]),
                line=n,
                raw_line=line,
                raw=rec,
                date=_date(str(rec.get("date", ""))),
                date_raw=str(rec.get("date", "")),
                robot=rec.get("robot"),
                env=rec.get("env"),
                symptom=str(rec.get("symptom") or ""),
                root_cause=str(rec.get("root_cause") or ""),
                root_cause_status=_status(rec),
                evidence=_evidence(rec.get("evidence")),
                fix_commits=_fix(rec.get("fix_commit")),
                test_added=None if rec.get("test_added") is None else str(rec.get("test_added")),
                logs=[str(x) for x in logs] if isinstance(logs, list) else [str(logs)],
                extra_keys=sorted(set(rec) - CORE),
            )
        )
    return out, errors
