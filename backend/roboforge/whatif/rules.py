"""A3 rule tables (config/whatif.yaml): which value inside which check is compared to which threshold."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..settings import get_settings

CMPS = ("<=", "<", ">=", ">", "==", "in")


@dataclass(frozen=True)
class Cond:
    value: str  # dotted path inside check["value"], or "re:<regex with one group>" on a string value
    cmp: str
    threshold: str
    sign: dict = field(default_factory=dict)  # {check name: -1} for direction-signed values

    @classmethod
    def from_dict(cls, d: dict) -> Cond:
        if d["cmp"] not in CMPS:
            raise ValueError(f"comparator {d['cmp']!r} not in {CMPS}")
        return cls(value=d["value"], cmp=d["cmp"], threshold=d["threshold"], sign=dict(d.get("sign") or {}))


@dataclass(frozen=True)
class Rule:
    check: re.Pattern
    conds: tuple[Cond, ...]


@dataclass(frozen=True)
class FamilyRules:
    name: str
    project: str
    path: re.Pattern
    fixed: frozenset[str]
    rules: tuple[Rule, ...]
    raw: dict

    @classmethod
    def from_dict(cls, name: str, d: dict) -> FamilyRules:
        return cls(
            name=name,
            project=d["project"],
            path=re.compile(d["path"]),
            fixed=frozenset(d.get("fixed", [])),
            rules=tuple(Rule(re.compile(r["check"]), tuple(Cond.from_dict(c) for c in r["conds"])) for r in d["rules"]),
            raw=d,
        )

    def rule_for(self, check: str) -> Rule | None:
        hits = [r for r in self.rules if r.check.fullmatch(check)]
        if len(hits) > 1:
            raise ValueError(f"family {self.name}: check {check!r} matches {len(hits)} rules")
        return hits[0] if hits else None


def load_rules(config_dir: Path | None = None) -> dict[str, FamilyRules]:
    base = Path(config_dir or get_settings().roboforge_config_dir)
    data = yaml.safe_load((base / "whatif.yaml").read_text())
    return {name: FamilyRules.from_dict(name, d) for name, d in data["families"].items()}
