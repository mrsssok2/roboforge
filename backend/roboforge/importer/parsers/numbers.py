"""Number expressions in table cells: a cell counts only if it IS numbers + unit words (design 14 S1)."""

from __future__ import annotations

import re

NUM = re.compile(r"(?<![\w.])[-+−]?\d+(?:[.,]\d+)*(?:[eE][-+]?\d+)?(?![\w.]*[A-Za-z_]\d)")
UNIT_WORDS = {
    "%",
    "mm",
    "cm",
    "m",
    "km",
    "s",
    "ms",
    "us",
    "min",
    "h",
    "m/s",
    "mps",
    "rad",
    "rad/s",
    "deg",
    "°",
    "n",
    "nm",
    "kg",
    "g",
    "hz",
    "fps",
    "mb",
    "gb",
    "kb",
    "px",
    "w",
    "v",
    "a",
    "j",
    "pts",
    "x",
    "k",
    "m.",
    "steps",
    "tries",
    "of",
    "mean",
    "range",
    "median",
    "max",
    "min.",
    "inf",
    "nan",
    "pass",
    "fail",
    "passed",
    "failed",
    "per",
}
SEPARATORS = re.compile(r"[\s/()\[\],;:=~≈±<>≤≥+\-–—|*`'\"]+")
CELL_MARKUP = re.compile(r"\*\*|__|`")


def clean_cell(cell: str) -> str:
    return CELL_MARKUP.sub("", cell).strip()


def numbers_in_cell(cell: str) -> list[tuple[float, str, str | None]] | None:
    """[(value, token, unit)] if the cell is a pure number expression, else None (prose, ids, empty)."""
    text = clean_cell(cell)
    if not text or len(text) > 60:
        return None
    tokens = list(NUM.finditer(text))
    if not tokens:
        return None
    rest = NUM.sub(" ", text)
    words = [w for w in SEPARATORS.split(rest.lower()) if w]
    if any(w not in UNIT_WORDS for w in words):
        return None
    out = []
    for i, m in enumerate(tokens):
        tok = m.group(0)
        after = text[m.end() : tokens[i + 1].start() if i + 1 < len(tokens) else len(text)]
        unit_m = re.match(r"\s*(%|°|[A-Za-z]+(?:/[A-Za-z]+)?)", after)
        unit = unit_m.group(1) if unit_m and unit_m.group(1).lower() in UNIT_WORDS - {"of", "per"} else None
        try:
            val = float(tok.replace("−", "-").replace(",", ""))
        except ValueError:
            return None
        out.append((val, tok, unit))
    return out


def first_number(cell: str) -> tuple[float, str, str | None] | None:
    nums = numbers_in_cell(cell)
    return nums[0] if nums else None
