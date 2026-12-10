"""CLAUDE.md rule 7: no secrets in tracked files (values come only from env vars)."""

import re
import subprocess

# NAME = literal value where NAME contains password/secret/token/api_key. No \b around the keyword: "_" is a word char,
# so \bpassword\b would miss POSTGRES_PASSWORD. Env references (${X}, ${{ ... }}, os.environ, process.env) are allowed.
SECRET_ASSIGNMENT = re.compile(
    r"""(?i)\w*(password|passwd|secret|api_key|token)\w*\s*[:=]\s*["']?(?!\$\{|os\.environ|process\.env)[^\s"'#]{6,}"""
)
# In code a secret would be a string literal; bare values there are expressions (`tokens = list(...)`, `x=False`).
SECRET_ASSIGNMENT_CODE = re.compile(
    r"""(?i)\w*(password|passwd|secret|api_key|token)\w*\s*[:=]\s*["'](?!\$\{)[^\s"'#]{6,}["']"""
)
CODE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".mts"}
PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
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
            assign = SECRET_ASSIGNMENT_CODE if path.suffix in CODE_SUFFIXES else SECRET_ASSIGNMENT
            if any(p.search(line) for p in PATTERNS) or assign.search(line):
                hits.append(f"{rel}:{n}: {line.strip()[:80]}")
    assert not hits, "secret-like strings:\n" + "\n".join(hits)


def test_pattern_catches_prefixed_names_and_allows_env_refs():
    assert SECRET_ASSIGNMENT.search("POSTGRES_PASSWORD=hunter2hunter2")
    assert SECRET_ASSIGNMENT.search("  db_password: 'abcdefgh'")
    assert not SECRET_ASSIGNMENT.search("POSTGRES_PASSWORD=")
    assert not SECRET_ASSIGNMENT.search("POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set it in .env}")
    assert not SECRET_ASSIGNMENT.search("POSTGRES_PASSWORD: ${{ github.run_id }}")
    # code files: only quoted literals count
    assert SECRET_ASSIGNMENT_CODE.search('db_password = "abcdefgh"')
    assert not SECRET_ASSIGNMENT_CODE.search("tokens = list(NUM.finditer(text))")
    assert not SECRET_ASSIGNMENT_CODE.search("url.render_as_string(hide_password=False)")
