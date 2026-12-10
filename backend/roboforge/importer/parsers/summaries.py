"""summary.json / result.json -> one run; *_thresholds.yaml -> thresholds (with YAML node lines)."""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath

import yaml

from . import ParsedResult, ParsedRun, quote_window
from .jsonpos import bool_leaves, numeric_leaves
from .split import run_split

SUMMARY_NAMES = re.compile(r"(^|_)(summary|result|results|metrics)\.json$")


def is_summary_json(path: str) -> bool:
    return path.startswith("docs/results/") and bool(SUMMARY_NAMES.search(PurePosixPath(path).name))


def parse_summary_json(text: str, path: str, max_results: int = 400) -> ParsedRun:
    obj = json.loads(text)
    lines = text.splitlines()
    run_name = str(PurePosixPath(path).parent) + "/" + PurePosixPath(path).name
    split, source, reason = run_split(path, "", set())
    run = ParsedRun(name=run_name, split=split, split_source=source, split_reason=reason, title=run_name)
    leaves = numeric_leaves(text)
    for key, val, tok, line, col in leaves[:max_results]:
        qcol, quote = quote_window(lines[line - 1], col, tok)
        run.results.append(
            ParsedResult(
                name=key,
                value=val,
                value_text=tok,
                line=line,
                quote=quote,
                quote_col=qcol,
                kind="json",
                split=run.split,
            )
        )
    run.truncated = max(0, len(leaves) - max_results)
    verdicts = [(k, v) for k, v in bool_leaves(obj) if re.search(r"(^|\.)(pass|passed|ok|success)$", k)]
    if len(verdicts) == 1:
        run.verdict = f"{verdicts[0][0]} = {verdicts[0][1]}"
    elif verdicts:
        run.verdict = f"{sum(v for _, v in verdicts)}/{len(verdicts)} pass flags true"
    return run


def parse_thresholds_yaml(text: str) -> list[tuple[str, float, str, int, int, str]]:
    """[(key.path, value, token, line, quote_col, quote)] for numeric scalars."""
    out = []
    lines = text.splitlines()

    def walk(node, path: str) -> None:
        if isinstance(node, yaml.MappingNode):
            for k, v in node.value:
                walk(v, f"{path}.{k.value}" if path else str(k.value))
        elif isinstance(node, yaml.SequenceNode):
            for i, v in enumerate(node.value):
                walk(v, f"{path}[{i}]")
        elif isinstance(node, yaml.ScalarNode) and node.style is None:
            tok = node.value
            try:
                val = float(tok)
            except ValueError:
                return
            if tok.lower() in {"nan", ".nan", "inf", ".inf"}:
                return
            line = node.start_mark.line + 1
            out.append((path, val, tok, line, *quote_window(lines[line - 1], node.start_mark.column, tok)))

    root = yaml.compose(text)
    if root is not None:
        walk(root, "")
    return out
