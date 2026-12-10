"""Parsers: committed text -> rows with exact provenance (line numbers are 1-based)."""

from dataclasses import dataclass, field

QUOTE_MAX = 240  # RF-INC-0001: never store a whole (possibly MB-long) line as the quote
SHORT_LINE = 400


def quote_window(line: str, pos: int, token: str) -> tuple[int, str]:
    """(column, quote): the whole line if short, else a window of <= QUOTE_MAX chars containing the token."""
    if len(line) <= SHORT_LINE:
        return 0, line
    pos = max(0, min(pos, len(line) - len(token)))
    start = max(0, pos - (QUOTE_MAX - len(token)) // 2)
    end = min(len(line), start + QUOTE_MAX)
    start = max(0, end - QUOTE_MAX)
    return start, line[start:end]


@dataclass
class ParsedResult:
    name: str
    value: float
    value_text: str  # the number token exactly as written (provenance check looks for it on the line)
    line: int
    quote: str  # the source line, or a <= QUOTE_MAX window of it starting at quote_col
    unit: str | None = None
    threshold: float | None = None
    threshold_text: str | None = None
    ok: bool | None = None
    comparator: str | None = None  # "<=" / ">=" only when the original verdict makes it unambiguous
    split: str | None = None
    kind: str = "table"  # table | check | verdict | json
    context: str | None = None  # nearest heading
    quote_col: int = 0


@dataclass
class ParsedRun:
    name: str
    split: str
    split_source: str = "none"
    split_reason: str = ""
    verdict: str | None = None
    verdict_line: int | None = None
    title: str | None = None
    results: list[ParsedResult] = field(default_factory=list)
    truncated: int = 0
