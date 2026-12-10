"""Results markdown -> one run with results from pipe tables, check tables and bold verdicts."""

from __future__ import annotations

import re

from . import ParsedResult, ParsedRun, quote_window
from .numbers import clean_cell, first_number, numbers_in_cell
from .split import run_split, split_of

HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
FENCE = re.compile(r"^\s{0,3}(```|~~~)")


def fenced_mask(lines: list[str]) -> list[bool]:
    """True for lines inside (or opening/closing) a fenced code block: a `# comment` there is not a heading."""
    out, inside = [], False
    for ln in lines:
        if FENCE.match(ln):
            out.append(True)
            inside = not inside
        else:
            out.append(inside)
    return out


def headings_of(text: str) -> list[tuple[int, str]]:
    """(line number, heading text) of real markdown headings (fenced code skipped)."""
    lines = text.splitlines()
    return [
        (i, h.group(2).strip())
        for i, (ln, f) in enumerate(zip(lines, fenced_mask(lines), strict=True), 1)
        if not f and (h := HEADING.match(ln))
    ]


SEP_ROW = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
VERDICT = re.compile(r"\*\*\s*(?:(\d+)\s*/\s*(\d+)\s*)?(PASS|FAIL|PASSED|FAILED)\b[^*]*\*\*")
YES = {"yes", "ok", "pass", "true", "✓", "y"}
NO = {"no", "fail", "false", "✗", "x", "n"}


def split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def is_table_row(line: str) -> bool:
    return "|" in line and bool(line.strip()) and not HEADING.match(line)


def parse_ok(cell: str) -> bool | None:
    c = clean_cell(cell).lower()
    return True if c in YES else False if c in NO else None


def infer_comparator(v: float, t: float, ok: bool | None) -> str | None:
    """Only when exactly one of <= / >= reproduces the original ok value."""
    if ok is None:
        return None
    le, ge = (v <= t) == ok, (v >= t) == ok
    return "<=" if le and not ge else ">=" if ge and not le else None


def parse_results_md(text: str, filename: str, max_results: int = 2000) -> ParsedRun:
    lines = text.splitlines()
    fenced = fenced_mask(lines)
    title = next((h for _, h in headings_of(text)), filename)
    run = ParsedRun(name=filename, split="unknown", title=title)
    headings: list[tuple[int, str]] = []  # stack of (level, text)
    section_split: str | None = None
    seen_splits: set[str] = set()
    i = 0

    def ctx() -> str | None:
        return " > ".join(h for _, h in headings) or None

    while i < len(lines):
        ln = lines[i]
        h = None if fenced[i] else HEADING.match(ln)
        if h:
            level, htext = len(h.group(1)), h.group(2).strip()
            headings = [x for x in headings if x[0] < level] + [(level, htext)]
            section_split = None
            for _, t in reversed(headings):
                if s := split_of(t):
                    section_split = s
                    break
            if section_split:
                seen_splits.add(section_split)
        for m in VERDICT.finditer(ln):
            if run.verdict is None:
                run.verdict = m.group(0).strip("*").strip()
                run.verdict_line = i + 1
            if m.group(1):
                run.results.append(
                    ParsedResult(
                        name=f"{(ctx() or title)[:120]} / passed",
                        value=float(m.group(1)),
                        value_text=m.group(1),
                        line=i + 1,
                        quote=ln,
                        unit=f"of {m.group(2)}",
                        kind="verdict",
                        split=section_split,
                        context=ctx(),
                    )
                )
        # table: header line followed by a separator line
        if "|" in ln and i + 1 < len(lines) and SEP_ROW.match(lines[i + 1]) and "|" in lines[i + 1]:
            header = [clean_cell(c) for c in split_row(ln)]
            hl = [c.lower() for c in header]
            is_check = len(hl) >= 3 and hl[0] == "check" and hl[1] == "value" and hl[2] == "threshold"
            j = i + 2
            while j < len(lines) and is_table_row(lines[j]):
                row = split_row(lines[j])
                label = clean_cell(row[0]) if row else ""
                if is_check and len(row) >= 3:
                    v, t = first_number(row[1]), first_number(row[2])
                    ok = parse_ok(row[3]) if len(row) > 3 else None
                    if v:
                        run.results.append(
                            ParsedResult(
                                name=label,
                                value=v[0],
                                value_text=v[1],
                                unit=v[2],
                                line=j + 1,
                                quote=lines[j],
                                threshold=t[0] if t else None,
                                threshold_text=t[1] if t else None,
                                ok=ok,
                                comparator=infer_comparator(v[0], t[0], ok) if t else None,
                                kind="check",
                                split=section_split,
                                context=ctx(),
                            )
                        )
                else:
                    for col in range(1, min(len(row), len(header))):
                        nums = numbers_in_cell(row[col])
                        if not nums:
                            continue
                        colname = header[col] or f"col{col}"
                        for k, (val, tok, unit) in enumerate(nums):
                            suffix = f" [{k + 1}]" if len(nums) > 1 else ""
                            run.results.append(
                                ParsedResult(
                                    name=f"{label} / {colname}{suffix}"[:300],
                                    value=val,
                                    value_text=tok,
                                    unit=unit,
                                    line=j + 1,
                                    quote=lines[j],
                                    split=section_split,
                                    context=ctx(),
                                )
                            )
                j += 1
            i = j
            continue
        i += 1
    run.split, run.split_source, run.split_reason = run_split(filename, title, seen_splits)
    if len(run.results) > max_results:
        run.truncated = len(run.results) - max_results
        run.results = run.results[:max_results]
    for r in run.results:  # long lines: store a bounded window, not the whole line (RF-INC-0001)
        r.quote_col, r.quote = quote_window(r.quote, r.quote.find(r.value_text), r.value_text)
        if r.split is None:
            r.split = run.split if run.split != "mixed" else "unknown"
    return run
