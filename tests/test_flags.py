"""CLAUDE.md rule 2: every feature is behind a flag in config/flags.yaml that is OFF by default."""

import re

import yaml

DEFAULT_ON_MARK = re.compile(r"#\s*DEFAULT-ON: user decision \d{4}-\d{2}-\d{2}")
FLAG_USE = re.compile(r"""is_on\(\s*["']([A-Za-z0-9_]+)["']""")


def _flags(repo):
    return yaml.safe_load((repo / "config/flags.yaml").read_text()) or {}


def test_flags_are_booleans_and_off(repo):
    flags = _flags(repo)
    assert flags, "config/flags.yaml has no flags"
    lines = {
        ln.split(":")[0].strip(): ln
        for ln in (repo / "config/flags.yaml").read_text().splitlines()
        if ln and not ln.startswith("#") and ":" in ln
    }
    for name, value in flags.items():
        assert isinstance(value, bool), f"flag {name} is not a boolean: {value!r}"
        if value:
            assert DEFAULT_ON_MARK.search(lines[name]), f"flag {name} is on without a recorded user decision"


def test_every_flag_used_in_code_exists(repo):
    flags = _flags(repo)
    used = set()  # test files are skipped: they use wrong names on purpose
    for sub in ("backend", "frontend/src"):
        for path in (repo / sub).rglob("*"):
            skip = {"node_modules", "tests"} & set(path.parts) or ".test." in path.name
            if path.suffix in {".py", ".ts", ".tsx"} and not skip:
                used |= set(FLAG_USE.findall(path.read_text(errors="replace")))
    missing = sorted(used - set(flags))
    assert not missing, f"flags used in code but missing from config/flags.yaml: {missing}"
