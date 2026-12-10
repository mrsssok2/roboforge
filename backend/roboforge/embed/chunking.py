"""Committed text -> chunks with exact 1-based line ranges (design 7 / 14 S3)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..importer.parsers.jsonpos import numeric_leaves

MAX_CHARS = 1400  # ~350 tokens for English text: a character budget, not a tokenizer count
OVERLAP_LINES = 2
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass
class ChunkData:
    line_start: int
    line_end: int
    heading: str | None
    text: str


def _split_lines(lines: list[tuple[int, str]], heading: str | None, max_chars: int) -> list[ChunkData]:
    """Pack (line_no, text) pairs into pieces <= max_chars (a single longer line becomes its own piece)."""
    out: list[ChunkData] = []
    cur: list[tuple[int, str]] = []
    size = 0
    for ln, t in lines:
        if cur and size + len(t) + 1 > max_chars:
            out.append(ChunkData(cur[0][0], cur[-1][0], heading, "\n".join(x for _, x in cur)))
            cur = cur[-OVERLAP_LINES:] if OVERLAP_LINES and len(cur) > OVERLAP_LINES else []
            size = sum(len(x) + 1 for _, x in cur)
        cur.append((ln, t))
        size += len(t) + 1
    if cur and any(x.strip() for _, x in cur):
        out.append(ChunkData(cur[0][0], cur[-1][0], heading, "\n".join(x for _, x in cur)))
    return out


def chunk_markdown(text: str, max_chars: int = MAX_CHARS) -> list[ChunkData]:
    """Sections at headings (heading path kept), each split into <= max_chars pieces with overlap."""
    sections: list[tuple[str | None, list[tuple[int, str]]]] = []
    stack: list[tuple[int, str]] = []
    cur: list[tuple[int, str]] = []
    heading: str | None = None
    for i, line in enumerate(text.splitlines(), 1):
        m = HEADING.match(line)
        if m:
            if cur:
                sections.append((heading, cur))
            level = len(m.group(1))
            stack = [h for h in stack if h[0] < level] + [(level, m.group(2).strip())]
            heading = " > ".join(h for _, h in stack)
            cur = []
        cur.append((i, line))
    if cur:
        sections.append((heading, cur))
    out: list[ChunkData] = []
    for h, lines in sections:
        out += _split_lines(lines, h, max_chars)
    return out


def chunk_plain(text: str, heading: str | None = None, max_chars: int = MAX_CHARS) -> list[ChunkData]:
    return _split_lines(list(enumerate(text.splitlines(), 1)), heading, max_chars)


def chunk_json_summary(text: str, path: str, max_leaves: int = 400, max_chars: int = MAX_CHARS) -> list[ChunkData]:
    """`key.path = value` lines (numeric leaves, same cap as the results), grouped; lines = source lines covered."""
    leaves = numeric_leaves(text)[:max_leaves]
    return _split_lines([(ln, f"{key} = {tok}") for key, _v, tok, ln, _c in leaves], path, max_chars)


def incident_text(
    project: str,
    ext_id: str,
    date: str,
    robot: str | None,
    env: str | None,
    symptom: str,
    root_cause: str,
    status: str,
    fix_commits: list[str],
) -> str:
    parts = [f"Incident {ext_id} in {project} ({date}); root cause status: {status}."]
    if robot:
        parts.append(f"Robot: {robot}.")
    if env:
        parts.append(f"Environment: {env}.")
    parts.append(f"Symptom: {symptom}")
    parts.append(f"Root cause: {root_cause}")
    if fix_commits:
        parts.append(f"Fix commits: {', '.join(fix_commits)}.")
    return "\n".join(parts)
