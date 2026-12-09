"""Feature flags (CLAUDE.md rule 2): config/flags.yaml, all default OFF.

A flag is turned on for one run with ROBOFORGE_FLAGS=name1,name2 (never by editing the file). Unknown names raise, so a
typo can never silently mean "off"."""

from pathlib import Path

import yaml

from .settings import get_settings


class UnknownFlag(KeyError):
    pass


def load_flags(config_dir: Path | None = None, run_overrides: str | None = None) -> dict[str, bool]:
    s = get_settings()
    path = (config_dir or s.roboforge_config_dir) / "flags.yaml"
    flags = {k: bool(v) for k, v in (yaml.safe_load(path.read_text()) or {}).items()}
    overrides = s.roboforge_flags if run_overrides is None else run_overrides
    for name in filter(None, (x.strip() for x in overrides.split(","))):
        if name not in flags:
            raise UnknownFlag(f"ROBOFORGE_FLAGS names unknown flag {name!r}")
        flags[name] = True
    return flags


def is_on(name: str, flags: dict[str, bool] | None = None) -> bool:
    flags = load_flags() if flags is None else flags
    if name not in flags:
        raise UnknownFlag(f"unknown flag {name!r}; add it to config/flags.yaml (default false)")
    return flags[name]
