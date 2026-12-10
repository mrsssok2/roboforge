"""dev / heldout / practice / unknown from keywords (design 3.4). Never guessed: no keyword -> unknown.

Every run split comes with its source and a human-readable reason (shown on the run page)."""

import re

HELDOUT = re.compile(r"held[-_ ]?out|\bblind\b|_blind|blind_", re.I)
PRACTICE = re.compile(r"\bpractice\b|not judged", re.I)
DEV = re.compile(r"\bdev\b|\bdev[-_ ]?(run|set|suite|scenario)|_dev\d*\b|\bdev\d+\b|_dev_|^dev_", re.I)
_NAMES = (("heldout", HELDOUT), ("practice", PRACTICE), ("dev", DEV))

# statements that MENTION a split without saying the thing IS in it
NEGATED = [
    re.compile(r"\b(?:not|no|never|without)\b[\s*_(]*(?:a |the |any )?(?:held[-_ ]?out|blind)\b", re.I),
    re.compile(
        r"(?:held[-_ ]?out|blind)\b[^.;|]{0,60}?\b(?:not run|never run|untouched|not yet|stays? untouched)", re.I
    ),
]


def split_of(text: str) -> str | None:
    hits = [name for name, rx in _NAMES if rx.search(text)]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        return "mixed"
    return None


# statements use WORDS only: `vln_dev_run.sh` is an identifier, "a blind policy" is not a held-out set
_STATEMENT = (
    ("heldout", re.compile(r"(?<![\w/.-])held[- ]?out(?![\w/.])|\bblind\s+(?:suite|set|test|run|session|eval)", re.I)),
    ("practice", re.compile(r"(?<![\w/.-])practice(?![\w/.])|\bnot judged\b", re.I)),
    ("dev", re.compile(r"(?<![\w/.-])dev(?![\w/.-])", re.I)),
)


def split_of_statement(text: str) -> str | None:
    """Split stated in prose: word forms only, and negated mentions ("not held-out", "held-out set ... not run")
    do not count."""
    for rx in NEGATED:
        text = rx.sub(" ", text)
    hits = [name for name, rx in _STATEMENT if rx.search(text)]
    return None if not hits else hits[0] if len(hits) == 1 else "mixed"


def _word(text: str, split: str) -> str:
    rx = dict(_NAMES)[split]
    m = rx.search(text)
    return m.group(0) if m else split


def run_split(filename: str, title: str, heading_splits: set[str]) -> tuple[str, str, str]:
    """-> (split, source, reason). Filename/title keywords, else the set of section splits."""
    for src, text in (("filename", filename), ("title", title)):
        s = split_of(text or "")
        if s and s != "mixed" and not (heading_splits - {s}):
            return s, src, f"{src} contains '{_word(text, s)}'"
    found = {s for s in (split_of(filename), split_of(title or "")) if s} | heading_splits
    if not found:
        return "unknown", "none", "no split stated in the filename, title or section headings"
    if found == {"mixed"}:
        return "mixed", "filename", "the filename or title names several splits"
    if len(found) == 1:
        s = found.pop()
        return s, "heading", f"section headings of this document say {s}"
    return "mixed", "heading", f"this document has sections of several splits: {', '.join(sorted(found))}"
