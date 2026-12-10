"""Split of a run from what OTHER committed text says about it (flag `split_refs`).

Sources, in order: (1) the run document's own preamble (text before its first `##` heading); (2) a link to the
run's file from another committed markdown file, where the link's table row or line, or else its section heading,
states the split; (3) a fork's byte-identical copy takes its parent run's split. Negated mentions ("not held-out",
"held-out set ... not run") do not count. A link whose context states no split, or several, decides nothing but is
still reported as the reason the run stays unknown."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass

from .parsers.markdown import fenced_mask
from .parsers.split import split_of_statement

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass(frozen=True)
class Ref:
    doc: str
    line: int
    split: str | None  # dev | heldout | practice | mixed | None (no split stated)
    where: str  # "row" text or "heading > path"
    via: str  # row | heading


def _strip_links(text: str) -> str:
    return LINK.sub(lambda m: m.group(0).split("](")[0].lstrip("["), text)


_SPLIT = r"(DEV|held[-_ ]?out|practice)"
# a preamble line counts only when it SCOPES the document's numbers to a split; a mere mention does not
# ("a blind policy", "held by rl_dev_run", "none comes from the practice set", "the held-out suite is untouched")
SCOPE = [
    re.compile(rf"\b{_SPLIT}\s+only\b", re.I),
    re.compile(
        rf"\b(?:all|every|the)\s+(?:numbers|results|scores|runs|episodes)\b[^.;]{{0,40}}?\bon the\s+{_SPLIT}\b", re.I
    ),
    re.compile(rf"\bthe\s+{_SPLIT}\s+(?:suite|set|split|episodes|runs?|session)\s+below\b", re.I),
]
_MARKUP = re.compile(r"[*_`]+")


def _norm_split(word: str) -> str:
    w = word.lower()
    return "dev" if w == "dev" else "practice" if w == "practice" else "heldout"


def preamble_split(text: str) -> tuple[str, int, str] | None:
    """(split, line, statement): a line before the first `##` heading that scopes the document to ONE split."""
    lines = text.splitlines()
    for i, (line, fenced) in enumerate(zip(lines, fenced_mask(lines), strict=True), 1):
        if fenced:
            continue
        if line.startswith("## "):
            return None
        if line.startswith("# ") or not line.strip():
            continue
        plain = " ".join(_MARKUP.sub(" ", _strip_links(line)).split())
        found = {_norm_split(m.group(1)) for rx in SCOPE for m in rx.finditer(plain)}
        if len(found) == 1:
            return found.pop(), i, line.strip()
    return None


def resolve_links(doc_path: str, line: str) -> list[str]:
    """Repo-relative targets of the markdown links on one line (external links and pure anchors dropped)."""
    out = []
    base = posixpath.dirname(doc_path)
    for m in LINK.finditer(line):
        target = m.group(1).split("#", 1)[0]
        if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("/"):
            continue
        is_dir = target.endswith("/")
        norm = posixpath.normpath(posixpath.join(base, target))
        if norm.startswith(".."):
            continue
        out.append(norm + "/" if is_dir else norm)
    return out


def link_refs(docs: dict[str, str], targets: set[str]) -> dict[str, list[Ref]]:
    """For each target path linked from any doc: every reference with the split its context states."""
    refs: dict[str, list[Ref]] = {}
    for doc, text in docs.items():
        stack: list[tuple[int, str]] = []
        lines = text.splitlines()
        for i, (line, fenced) in enumerate(zip(lines, fenced_mask(lines), strict=True), 1):
            m = None if fenced else HEADING.match(line)
            if m:
                level = len(m.group(1))
                stack = [h for h in stack if h[0] < level] + [(level, m.group(2).strip())]
                continue
            links = resolve_links(doc, line)
            if not links:
                continue
            row = _strip_links(line).strip()
            heading = " > ".join(h for _, h in stack)
            s_row = split_of_statement(row)
            if s_row:
                split, where, via = s_row, row, "row"
            else:
                # the section heading decides; cite that heading (the full path is too long to read)
                split, where, via = (
                    (split_of_statement(stack[-1][1]), stack[-1][1], "heading") if stack else (None, heading, "heading")
                )
            for link in links:
                hits = [t for t in targets if t == link or (link.endswith("/") and t.startswith(link))]
                for t in hits:
                    if t != doc:
                        refs.setdefault(t, []).append(Ref(doc, i, split, where[:160], via))
    return refs


def decide(refs: list[Ref]) -> tuple[str, str] | None:
    """-> (split, reason) when the references agree on one split; None when they decide nothing."""
    stated = {r.split for r in refs if r.split and r.split != "mixed"}
    cite = "; ".join(f"{r.doc}:{r.line} ({r.via} '{r.where}')" for r in refs[:3])
    if len(stated) == 1:
        s = stated.pop()
        return s, f"linked as {s} from {cite}"
    if len(stated) > 1:
        return "mixed", f"linked under several splits ({', '.join(sorted(stated))}) from {cite}"
    return None


def no_split_reason(refs: list[Ref]) -> str:
    cite = "; ".join(f"{r.doc}:{r.line} under '{r.where}'" for r in refs[:3])
    return f"linked from {cite} with no DEV / held-out / practice label (or an ambiguous one)"
