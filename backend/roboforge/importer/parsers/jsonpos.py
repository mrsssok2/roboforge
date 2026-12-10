"""JSON numeric leaves with their line numbers (a small position-tracking scanner; json.loads keeps no positions)."""

from __future__ import annotations

import json
import re

WS = re.compile(r"[ \t\r\n]*")
NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][-+]?\d+)?")
STRING = re.compile(r'"(?:[^"\\]|\\.)*"', re.S)


def numeric_leaves(text: str) -> list[tuple[str, float, str, int, int]]:
    """[(key.path, value, token as written, 1-based line, 0-based column)] for every number in the document."""
    out: list[tuple[str, float, str, int, int]] = []
    line_starts = [0] + [m.end() for m in re.finditer(r"\n", text)]

    def line_of(pos: int) -> int:
        lo, hi = 0, len(line_starts)
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if line_starts[mid] <= pos:
                lo = mid
            else:
                hi = mid
        return lo + 1

    def ws(pos: int) -> int:
        return WS.match(text, pos).end()

    def value(pos: int, path: str) -> int:
        pos = ws(pos)
        c = text[pos]
        if c == "{":
            pos = ws(pos + 1)
            if text[pos] == "}":
                return pos + 1
            while True:
                m = STRING.match(text, ws(pos))
                key = json.loads(m.group(0))
                pos = ws(m.end())
                assert text[pos] == ":"
                pos = value(pos + 1, f"{path}.{key}" if path else key)
                pos = ws(pos)
                if text[pos] == ",":
                    pos += 1
                    continue
                assert text[pos] == "}"
                return pos + 1
        if c == "[":
            pos = ws(pos + 1)
            if text[pos] == "]":
                return pos + 1
            k = 0
            while True:
                pos = value(pos, f"{path}[{k}]")
                k += 1
                pos = ws(pos)
                if text[pos] == ",":
                    pos += 1
                    continue
                assert text[pos] == "]"
                return pos + 1
        if c == '"':
            return STRING.match(text, pos).end()
        m = NUMBER.match(text, pos)
        if m:
            ln = line_of(pos)
            out.append((path, float(m.group(0)), m.group(0), ln, pos - line_starts[ln - 1]))
            return m.end()
        for lit in ("true", "false", "null", "NaN", "Infinity", "-Infinity"):
            if text.startswith(lit, pos):
                return pos + len(lit)
        raise ValueError(f"bad JSON at {pos}")

    value(0, "")
    return out


def bool_leaves(obj, path: str = "") -> list[tuple[str, bool]]:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += bool_leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for k, v in enumerate(obj):
            out += bool_leaves(v, f"{path}[{k}]")
    elif isinstance(obj, bool):
        out.append((path, obj))
    return out
