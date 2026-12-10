"""'Test split / test set' as its own split `test_split` (flag `dataset_test_split`, project option
`dataset_test_split` in config/import.yaml; user decision 2026-12-10).

gurdy2 predates the rule "held-out = committed before the run, never tuned on", so its dataset test split (train / val /
test) is NOT held-out. A run gets `test_split` only where a committed statement says test split / test set explicitly:
(1) the run document's title, (2) a preamble line (before the first `##`) that scopes the numbers to it ("on the
held-out test split", "Test splits, score >= ..."), (3) a link row in another document whose own words say test set.
A held-out label that rests ONLY on test-set wording (a heading "Held out from the test set") is withdrawn: such a run
goes back to unknown, with that reason. Nothing is guessed: a bare mention elsewhere decides nothing."""

from __future__ import annotations

import re

from .parsers.markdown import fenced_mask, headings_of
from .parsers.split import split_of
from .split_refs import _strip_links, resolve_links

TEST = re.compile(r"(?<![\w/.-])test[ -](?:split|set)s?(?![\w/.-])", re.I)
NEG = re.compile(r"\b(?:not|never|no)\s+(?:\w+\s+){0,3}?test[ -](?:split|set)s?\b", re.I)
SCOPE = [
    re.compile(r"\bon\s+(?:the|both)\b[^.;]{0,40}?\btest[ -](?:split|set)s?\b", re.I),
    re.compile(r"^test[ -](?:split|set)s?\b", re.I),
]
_MARKUP = re.compile(r"[*_`]+")
TOOLTIP = (
    "dataset test split (train / val / test) as written in the committed doc; not a held-out set: this project "
    "predates the rule 'held-out = committed before the run, never tuned on'"
)


def _plain(text: str) -> str:
    return " ".join(_MARKUP.sub(" ", _strip_links(text)).split())


def says_test(text: str) -> bool:
    """Word forms only ('testset_v1.yaml' and 'test_split.py' are identifiers); negated mentions do not count."""
    t = re.sub(r"`[^`]*`", " ", text)  # code spans are identifiers
    t = NEG.sub(" ", _plain(t))
    return bool(TEST.search(t))


def title_of(text: str) -> str | None:
    return next((h for _, h in headings_of(text)), None)


def preamble_test(text: str) -> tuple[int, str] | None:
    lines = text.splitlines()
    for i, (line, fenced) in enumerate(zip(lines, fenced_mask(lines), strict=True), 1):
        if fenced:
            continue
        if line.startswith("## "):
            return None
        if line.startswith("# ") or not line.strip():
            continue
        plain = NEG.sub(" ", _plain(line))
        if any(rx.search(plain) for rx in SCOPE):
            return i, line.strip()
    return None


def rows_saying_test(docs: dict[str, str], targets: set[str]) -> dict[str, list[tuple[str, int, str]]]:
    """target -> [(doc, line, row text)] for link lines whose own words say test set / test split."""
    out: dict[str, list[tuple[str, int, str]]] = {}
    for doc, text in docs.items():
        lines = text.splitlines()
        for i, (line, fenced) in enumerate(zip(lines, fenced_mask(lines), strict=True), 1):
            if fenced or not (links := resolve_links(doc, line)):
                continue
            row = _strip_links(line).strip()
            if not says_test(row):
                continue
            for t in targets:
                if t != doc and any(t == lk or (lk.endswith("/") and t.startswith(lk)) for lk in links):
                    out.setdefault(t, []).append((doc, i, row[:200]))
    return out


def decide_test_split(text: str | None, rows: list[tuple[str, int, str]]) -> tuple[str, str] | None:
    """-> (source, reason) when a committed statement puts the run on the dataset test split."""
    if text:
        if (t := title_of(text)) and says_test(t):
            return "title", f"title says test set / test split: '{t[:160]}'"
        if p := preamble_test(text):
            return "preamble", f"this document's preamble, line {p[0]}: '{p[1][:200]}'"
    if rows:
        cite = "; ".join(f"{d}:{n} row '{r[:120]}'" for d, n, r in rows[:3])
        return "link", f"linked from {cite}"
    return None


def heldout_only_from_test_wording(text: str) -> str | None:
    """The first held-out heading when EVERY heading that says held-out speaks of the test set; else None."""
    held = [h for _, h in headings_of(text) if split_of(h) == "heldout"]
    if held and all(says_test(h) for h in held):
        return held[0]
    return None
