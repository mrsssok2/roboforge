"""Split from committed statements (preamble, links from other docs, inheritance). Never guessed."""

from roboforge.importer.parsers.split import run_split, split_of_statement
from roboforge.importer.split_refs import link_refs, preamble_split, resolve_links

README = """# Robot
## Results
DEV = development set; Held-out = a set used once.

### Copy-me, teach mode
| What | Result | Source |
|---|---|---|
| Legs | **16/17** | [legs1](docs/results/data/legs1/gazebo/result.json) |

### RL (MuJoCo), DEV
| What | Result | Source |
|---|---|---|
| Display | 5/5 | [display](docs/results/data/rl/display/result.json) |
| Dry runs (diagnostic) | fell | [dry](docs/results/data/rl/dry/) |
| Voice (DEV suite, not held-out) | FAIL | [voice](docs/results/data/voice/result.json) |

### RL, held-out (one shot each)
| Stage 2 | FAIL | [plan](docs/plan.md), [s2](results/s2.md) |
| Mixed row DEV and held-out | x | [both](docs/results/both.json) |
"""


def test_statement_negations():
    assert split_of_statement("DEV suite, not held-out") == "dev"
    assert split_of_statement("DEV only; no held-out.") == "dev"
    assert split_of_statement("The held-out walking set was **not run**") is None
    assert split_of_statement("Practice sessions (**NOT judged**)") == "practice"
    assert split_of_statement("held-out test split") == "heldout"
    assert split_of_statement("DEV and held-out") == "mixed"


def test_run_split_reports_its_reason():
    assert run_split("docs/results/x_heldout_v3.md", "T", set()) == (
        "heldout",
        "filename",
        "filename contains 'heldout'",
    )
    s, src, why = run_split("docs/results/a.md", "A", set())
    assert (s, src) == ("unknown", "none")


def test_preamble():
    text = "# Stage-2 round 3\n\nNumbers in summary.json. DEV only; no held-out.\n\n## Table\nheld-out later\n"
    assert preamble_split(text) == ("dev", 3, "Numbers in summary.json. DEV only; no held-out.")
    assert preamble_split("# T\n\nnothing here\n## DEV\n") is None


def test_resolve_links_relative_and_dirs():
    links = resolve_links(
        "docs/results/index.md", "[a](data/x/result.json) [b](../plan.md#s2) [c](http://x) [d](data/y/)"
    )
    assert links == ["docs/results/data/x/result.json", "docs/plan.md", "docs/results/data/y/"]


def test_link_refs_from_rows_and_headings():
    targets = {
        "docs/results/data/legs1/gazebo/result.json",
        "docs/results/data/rl/display/result.json",
        "docs/results/data/rl/dry/run1_summary.json",
        "docs/results/data/voice/result.json",
        "results/s2.md",
        "docs/results/both.json",
        "docs/results/unlinked.json",
    }
    refs = link_refs({"README.md": README}, targets)
    assert refs["docs/results/data/rl/display/result.json"][0].split == "dev"
    assert refs["docs/results/data/rl/display/result.json"][0].line == 13
    assert "RL (MuJoCo), DEV" in refs["docs/results/data/rl/display/result.json"][0].where
    assert refs["docs/results/data/rl/dry/run1_summary.json"][0].split == "dev"  # directory link
    assert refs["docs/results/data/voice/result.json"][0].split == "dev"  # "not held-out" negated
    assert refs["results/s2.md"][0].split == "heldout"
    assert refs["docs/results/data/legs1/gazebo/result.json"][0].split is None  # linked, no split stated
    assert refs["docs/results/both.json"][0].split == "mixed"
    assert "docs/results/unlinked.json" not in refs


def test_preamble_needs_an_explicit_scope_statement():
    """Real false positives seen on the five projects (2026-12-10): mentions are not statements about the run."""
    for line in (
        "Question: can a blind RL policy keep walking when one leg dies?",
        "none comes from the practice set or the B6 set (checked by grep).",
        "- **Waiting for the lock.** the lock was held by `gurdy4:rl_dev_run` for 27 min",
        "These fixes are NOT yet evaluated: the held-out suite is untouched",
        "**`ood_v1` stays held out**: no sentence of it is in the v2 training data",
        "> backing up to an object is no longer blind; a held",
        "fetch DEV 42/42, brain 1628 passed",
        "**Recommendation: keep `a` as the default. `b` does not beat it on any held-out measure**",
    ):
        assert preamble_split(f"# T\n\n{line}\n## next\n") is None, line
    for line, split in (
        ("All numbers below are on the **held-out test split** (314 images, 487 boxes).", "heldout"),
        ("numbers in summary.json. DEV only; no held-out.", "dev"),
        ("real arm, no LLM.** The DEV suite below was written by the assistant and is **not held-out**.", "dev"),
    ):
        assert preamble_split(f"# T\n\n{line}\n## next\n")[0] == split, line


def test_statement_ignores_identifiers_and_blind_adjectives():
    assert split_of_statement("ran `scripts/vln_dev_run.sh` twice") is None
    assert split_of_statement("a blind RL policy (proprioception only)") is None
    assert split_of_statement("replayed on the blind suite") == "heldout"
    assert split_of_statement("RL (MuJoCo / MJX), DEV") == "dev"
