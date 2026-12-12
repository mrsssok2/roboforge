"""Project names as people write them ("Gurdy 4.0", "the humanoid") -> project filter (config/project_aliases.yaml)."""

from __future__ import annotations

import re
from functools import lru_cache

import yaml

from ..settings import get_settings


@lru_cache
def _patterns() -> dict[str, list[re.Pattern]]:
    raw = yaml.safe_load((get_settings().roboforge_config_dir / "project_aliases.yaml").read_text())
    return {p: [re.compile(rx, re.I) for rx in rxs] for p, rxs in raw.items()}


def projects_named(question: str) -> set[str] | None:
    """The projects a question names, or None (search all)."""
    found = {p for p, rxs in _patterns().items() if any(rx.search(question) for rx in rxs)}
    return found or None


def name_patterns() -> list[re.Pattern]:
    """All project-name patterns (the guard ignores names like "Gurdy 4.0" when checking numbers)."""
    return [rx for rxs in _patterns().values() for rx in rxs]
