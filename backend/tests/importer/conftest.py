"""Importer test fixtures; repo helpers live in backend/tests/repo_fixtures.py (shared with the API tests)."""

import pytest
from repo_fixtures import (  # noqa: F401  (re-exported for `from .conftest import ...`)
    INCIDENT,
    REPO_ROOT,
    RESULT_MD,
    git,
    make_project,
    tree_digest,
    write,
)

from roboforge.importer.config import load_import_config


@pytest.fixture
def project(tmp_path):
    return make_project(tmp_path)


@pytest.fixture
def cfg():
    return load_import_config(REPO_ROOT / "config/import.yaml")
