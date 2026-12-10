"""Read-only access to a project's COMMITTED files (CLAUDE.md rule 1, design 14 S1).

Only allowlisted git subcommands run; GIT_OPTIONAL_LOCKS=0 stops git from refreshing the index (a write). Files are
listed from the commit's tree, never from the working folder, so untracked / git-ignored files cannot be reached.
`read()` refuses denied and held-out-data paths before any object is fetched."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import ImportConfig, PathClass

ALLOWED_SUBCOMMANDS = frozenset({"rev-parse", "ls-tree", "cat-file", "log"})
GIT_ENV = {
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "LC_ALL": "C",
}
GIT_PREFIX = ["-c", "core.fsmonitor=false", "-c", "safe.directory=*", "-c", "core.quotepath=false"]


class ForbiddenRead(PermissionError):
    pass


@dataclass(frozen=True)
class TreeEntry:
    path: str
    blob_sha: str
    size: int


class GitReader:
    def __init__(self, repo: Path, cfg: ImportConfig):
        self.repo = Path(repo)
        self.cfg = cfg
        self.reads: list[str] = []  # every path whose content was read (tests audit this)

    def _git(self, *args: str, input: bytes | None = None) -> bytes:
        if not args or args[0] not in ALLOWED_SUBCOMMANDS:
            raise ForbiddenRead(f"git subcommand not allowed: {args[:1]}")
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), **GIT_ENV}
        return subprocess.run(
            ["git", *GIT_PREFIX, "-C", str(self.repo), *args],
            input=input,
            capture_output=True,
            check=True,
            env=env,
        ).stdout

    def resolve(self, branch: str) -> str:
        return self._git("rev-parse", "--verify", f"{branch}^{{commit}}").decode().strip()

    def commit_time(self, commit: str) -> str:
        return self._git("log", "-1", "--format=%cI", commit).decode().strip()

    def tree(self, commit: str) -> list[TreeEntry]:
        out = self._git("ls-tree", "-r", "-l", "-z", commit)
        entries = []
        for rec in out.split(b"\0"):
            if not rec:
                continue
            meta, path = rec.split(b"\t", 1)
            _mode, typ, sha, size = meta.split()
            if typ != b"blob":  # submodules (commit) are skipped
                continue
            entries.append(TreeEntry(path.decode(), sha.decode(), int(size)))
        return entries

    def last_commits(self, commit: str, paths: set[str]) -> dict[str, tuple[str, str]]:
        """path -> (last commit touching it, its ISO date), from ONE log pass (newest first)."""
        out = self._git("log", "--format=\x01%H %cI", "--name-only", "--no-renames", "-z", commit, "--", *sorted(paths))
        found: dict[str, tuple[str, str]] = {}
        cur: tuple[str, str] | None = None
        for tok in out.split(b"\0"):
            for part in tok.split(b"\n"):
                if part.startswith(b"\x01"):
                    sha, date = part[1:].decode().split(" ", 1)
                    cur = (sha, date)
                elif part and cur:
                    p = part.decode()
                    if p in paths and p not in found:
                        found[p] = cur
        return found

    def read(self, entry: TreeEntry) -> bytes:
        """Content of a committed blob. Refuses anything that is not PARSE class."""
        cls = self.cfg.classify(entry.path, entry.size)
        if cls is not PathClass.PARSE:
            raise ForbiddenRead(f"{entry.path}: class {cls}, content may not be read")
        self.reads.append(entry.path)
        return self._git("cat-file", "blob", entry.blob_sha)

    def read_many(self, entries: list[TreeEntry]) -> dict[str, bytes]:
        """Batch read (one cat-file process). Every path is checked first; one forbidden path aborts all."""
        for e in entries:
            cls = self.cfg.classify(e.path, e.size)
            if cls is not PathClass.PARSE:
                raise ForbiddenRead(f"{e.path}: class {cls}, content may not be read")
        if not entries:
            return {}
        out = self._git("cat-file", "--batch", input="".join(f"{e.blob_sha}\n" for e in entries).encode())
        result, pos = {}, 0
        for e in entries:
            nl = out.index(b"\n", pos)
            sha, typ, size = out[pos:nl].split()
            assert sha.decode() == e.blob_sha and typ == b"blob", (sha, typ)
            start = nl + 1
            result[e.path] = out[start : start + int(size)]
            pos = start + int(size) + 1
        self.reads.extend(e.path for e in entries)
        return result

    def show_at(self, commit: str, path: str) -> bytes:
        """Provenance check: content of `path` at `commit` (PARSE class only; no size limit for the check)."""
        if self.cfg.is_denied(path) or self.cfg.is_heldout_data(path):
            raise ForbiddenRead(f"{path}: denied / held-out data")
        self.reads.append(path)
        return self._git("cat-file", "blob", f"{commit}:{path}")
