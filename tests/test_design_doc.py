"""docs/design.md keeps exactly one stage "Status:" line (user request 2026-12-10)."""


def test_single_status_line(repo):
    lines = [ln for ln in (repo / "docs/design.md").read_text().splitlines() if ln.startswith("Status:")]
    assert len(lines) == 1, lines
