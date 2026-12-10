"""config/import.yaml: projects + path classes (design 3.2 / 3.3, decisions D1 / D2)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

import yaml

from ..settings import get_settings


class PathClass(StrEnum):
    DENIED = "denied"  # never read; only counted
    HELDOUT_DATA = "heldout_data"  # path + size + commit only
    PARSE = "parse"  # read + stored (+ parsed where a parser exists)
    LIST_ONLY = "list_only"  # path + size + commit only (logs, too large)
    IGNORED = "ignored"  # outside the allowlist (code, binaries): not stored


@dataclass(frozen=True)
class ProjectCfg:
    name: str
    path: Path
    branch: str
    fork_of: str | None = None
    dataset_test_split: bool = False  # 'test split / test set' is a dataset split, not held-out (gurdy2)
    dataset_test_split_copies_of: str | None = None  # same rule, only for byte-identical copies of that project


@dataclass
class ImportConfig:
    projects: dict[str, ProjectCfg]
    allow: list[str]
    list_only: list[str]
    deny: list[str]
    heldout_data: list[str]
    max_parse_bytes: int
    _allow_re: list[re.Pattern] = field(default_factory=list, repr=False)
    _list_re: list[re.Pattern] = field(default_factory=list, repr=False)
    _deny_re: list[re.Pattern] = field(default_factory=list, repr=False)
    _heldout_re: list[re.Pattern] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        self._allow_re = [glob_to_re(g) for g in self.allow]
        self._list_re = [glob_to_re(g) for g in self.list_only]
        self._deny_re = [re.compile(p) for p in self.deny]
        self._heldout_re = [re.compile(p) for p in self.heldout_data]

    def is_denied(self, path: str) -> bool:
        return any(r.search(path) for r in self._deny_re)

    def is_heldout_data(self, path: str) -> bool:
        return any(r.search(path) for r in self._heldout_re)

    def classify(self, path: str, size: int) -> PathClass:
        """Order matters: deny first, then held-out data, then the allowlist."""
        if self.is_denied(path):
            return PathClass.DENIED
        if self.is_heldout_data(path):
            return PathClass.HELDOUT_DATA
        if any(r.fullmatch(path) for r in self._list_re):
            return PathClass.LIST_ONLY
        if any(r.fullmatch(path) for r in self._allow_re):
            return PathClass.PARSE if size <= self.max_parse_bytes else PathClass.LIST_ONLY
        return PathClass.IGNORED


def glob_to_re(glob: str) -> re.Pattern:
    """`**/` = zero or more directories, `*` = any chars except `/`, `?` = one char except `/`."""
    out, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out += "(?:[^/]+/)*"
            i += 3
        elif glob.startswith("**", i):
            out += ".*"
            i += 2
        elif glob[i] == "*":
            out += "[^/]*"
            i += 1
        elif glob[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(glob[i])
            i += 1
    return re.compile(out)


def load_import_config(path: Path | None = None, projects_dir: Path | None = None) -> ImportConfig:
    s = get_settings()
    raw = yaml.safe_load((path or s.roboforge_config_dir / "import.yaml").read_text())
    base = projects_dir or (
        Path(os.environ["ROBOFORGE_PROJECTS_DIR"]) if os.environ.get("ROBOFORGE_PROJECTS_DIR") else None
    )
    projects = {}
    for name, p in raw["projects"].items():
        repo = base / name if base else Path(os.path.expanduser(p["path"]))
        projects[name] = ProjectCfg(
            name,
            repo,
            p["branch"],
            p.get("fork_of"),
            bool(p.get("dataset_test_split", False)),
            p.get("dataset_test_split_copies_of"),
        )
    return ImportConfig(
        projects=projects,
        allow=raw["allow"],
        list_only=raw.get("list_only", []),
        deny=raw["deny"],
        heldout_data=raw.get("heldout_data", []),
        max_parse_bytes=int(raw.get("max_parse_bytes", 2_000_000)),
    )


@lru_cache
def default_config() -> ImportConfig:
    return load_import_config()
