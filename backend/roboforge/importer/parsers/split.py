"""dev / heldout / practice / unknown from keywords (design 3.4). Never guessed: no keyword -> unknown."""

import re

HELDOUT = re.compile(r"held[-_ ]?out|\bblind\b|_blind|blind_", re.I)
PRACTICE = re.compile(r"\bpractice\b|not judged", re.I)
DEV = re.compile(r"\bdev\b|\bdev[-_ ]?(run|set|suite|scenario)|_dev\d*\b|\bdev\d+\b|_dev_|^dev_", re.I)


def split_of(text: str) -> str | None:
    hits = [name for name, rx in (("heldout", HELDOUT), ("practice", PRACTICE), ("dev", DEV)) if rx.search(text)]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        return "mixed"
    return None


def run_split(filename: str, title: str, heading_splits: set[str]) -> str:
    """Run split: filename/title keywords, else the set of section splits; several kinds -> mixed."""
    found = {s for s in (split_of(filename), split_of(title)) if s} | heading_splits
    if not found:
        return "unknown"
    return found.pop() if len(found) == 1 else "mixed"
