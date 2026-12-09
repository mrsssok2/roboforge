"""CLAUDE.md rule 7: no secrets in tracked files (values come only from env vars)."""

import re
import subprocess

PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    # key = literal value (not empty, not an env reference like ${X} / os.environ / process.env)
    re.compile(
        r"""(?i)\b(password|passwd|secret|api_key|token)\b\s*[:=]\s*["']?(?!\$\{|os\.environ|process\.env)[^\s"'#]{6,}"""
    ),
]
SKIP_SUFFIXES = {".png", ".jpg", ".gif", ".ico", ".woff", ".woff2", ".lock"}
SKIP_FILES = {"tests/test_no_secrets.py", "frontend/package-lock.json"}


def test_no_secret_like_strings_in_tracked_files(repo):
    files = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    hits = []
    for rel in files:
        path = repo / rel
        if rel in SKIP_FILES or path.suffix in SKIP_SUFFIXES or not path.is_file():
            continue
        for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            if any(p.search(line) for p in PATTERNS):
                hits.append(f"{rel}:{n}: {line.strip()[:80]}")
    assert not hits, "secret-like strings:\n" + "\n".join(hits)
