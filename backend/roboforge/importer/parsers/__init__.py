"""Parsers: committed text -> rows with exact provenance (line numbers are 1-based)."""

from dataclasses import dataclass, field


@dataclass
class ParsedResult:
    name: str
    value: float
    value_text: str  # the number token exactly as written (provenance check looks for it on the line)
    line: int
    quote: str  # the full source line
    unit: str | None = None
    threshold: float | None = None
    threshold_text: str | None = None
    ok: bool | None = None
    comparator: str | None = None  # "<=" / ">=" only when the original verdict makes it unambiguous
    split: str | None = None
    kind: str = "table"  # table | check | verdict | json
    context: str | None = None  # nearest heading


@dataclass
class ParsedRun:
    name: str
    split: str
    verdict: str | None = None
    verdict_line: int | None = None
    title: str | None = None
    results: list[ParsedResult] = field(default_factory=list)
    truncated: int = 0
