"""Eval scoring for Ask RoboForge and the baseline (docs/rag_heldout_format.md, "How it is scored").

- answer accuracy (answerable questions): answered, every must_include present (fact: text or an alternative,
  case-insensitive; number: a number in the answer within tolerance)
- citation accuracy (answerable): at least one cited source is a gold source (same project, or a humanoid file that
  project inherited; same path; line ranges overlap when the gold gives lines)
- hallucination rate (answers given): numbers / digit-bearing IDs in the answer that no CITED source contains
  (same tokenizer as the guard: for Ask RoboForge this is a re-check of the guard, not an independent judge)
- refusal correctness (all): answerable -> answered, unanswerable -> "not found in the sources"
"""

from __future__ import annotations

import re
import statistics

from .aliases import name_patterns
from .guard import numbers_in, question_patterns

NUM = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def parse_lines(spec) -> list[tuple[int, int]]:
    out = []
    for part in str(spec or "").split(","):
        m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", part)
        if m:
            out.append((int(m.group(1)), int(m.group(2) or m.group(1))))
    return out


def numbers_of(text: str) -> list[float]:
    return [float(m.group(0).replace(",", "")) for m in NUM.finditer(text)]


def _has(item: dict, answer: str) -> bool:
    if item["type"] == "number":
        tol = float(item.get("tolerance") or 0)
        return any(abs(v - float(item["value"])) <= tol + 1e-9 for v in numbers_of(answer))
    low = answer.lower()
    return any(t.lower() in low for t in [item["text"], *item.get("alternatives", [])] if t)


def _gold_match(c: dict, g: dict) -> bool:
    if c["path"] != g["path"] or g["project"] not in {c["project"], *c.get("also_in", [])}:
        return False
    ranges = parse_lines(g.get("lines"))
    return not ranges or any(a <= c["line_end"] and c["line_start"] <= b for a, b in ranges)


def _unsupported(answer: str, cited: list[dict], question: str = "") -> list[str]:
    texts = " \n".join(c["text"] for c in cited)
    have = set(numbers_in(texts))
    low = texts.lower()
    # "Gurdy 4.0", and names the question gave ("lab4", "Phase 4"), are not measured numbers (same rules as the guard)
    for rx in name_patterns() + question_patterns(question):
        answer = rx.sub(" ", answer)
    out = []
    for tok in numbers_in(answer):
        if tok in have or ("/" not in tok and not tok.replace(".", "").isdigit() and tok.lower() in low):
            continue
        out.append(tok)
    return out


def score_one(q: dict, out: dict) -> dict:
    found = bool(out.get("found"))
    answer = out.get("answer") or ""
    cited = out.get("cited") or []
    r = {"id": q["id"], "answerable": q["answerable"], "found": found, "refusal_ok": found == q["answerable"]}
    if q["answerable"]:
        missing = [m for m in q["must_include"] if not (found and _has(m, answer))]
        hits = [c for c in cited if any(_gold_match(c, g) for g in q["gold_sources"])] if found else []
        r |= {
            "answer_ok": found and not missing,
            "missing": missing,
            "citation_ok": bool(hits),
            "citation_precision": round(len(hits) / len(cited), 3) if cited and found else None,
        }
    else:
        r |= {"answer_ok": None, "missing": [], "citation_ok": None, "citation_precision": None}
    r["hallucinated"] = _unsupported(answer, cited, q.get("question", "")) if found else []
    r["latency_s"] = out.get("latency_s")
    return r


def _rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None}


def aggregate(rows: list[dict]) -> dict:
    ans = [r for r in rows if r["answerable"]]
    found = [r for r in rows if r["found"]]
    lat = [r["latency_s"] for r in rows if r["latency_s"] is not None]
    return {
        "n": len(rows),
        "answerable": len(ans),
        "unanswerable": len(rows) - len(ans),
        "answer_accuracy": _rate(sum(bool(r["answer_ok"]) for r in ans), len(ans)),
        "citation_accuracy": _rate(sum(bool(r["citation_ok"]) for r in ans), len(ans)),
        "refusal_correctness": _rate(sum(r["refusal_ok"] for r in rows), len(rows)),
        "hallucination_rate": _rate(sum(bool(r["hallucinated"]) for r in found), len(found)),
        "false_refusals": sum(r["answerable"] and not r["found"] for r in rows),
        "answered_unanswerable": sum((not r["answerable"]) and r["found"] for r in rows),
        "latency_s": {"mean": statistics.fmean(lat), "median": statistics.median(lat), "max": max(lat)}
        if lat
        else None,
    }
