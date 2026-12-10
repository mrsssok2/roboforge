"""Parser tests on synthetic snippets shaped like the surveyed formats (not copies of project content)."""

import json

from roboforge.importer.parsers import QUOTE_MAX, quote_window
from roboforge.importer.parsers.incidents import parse_incidents
from roboforge.importer.parsers.jsonpos import numeric_leaves
from roboforge.importer.parsers.markdown import infer_comparator, parse_results_md
from roboforge.importer.parsers.numbers import numbers_in_cell
from roboforge.importer.parsers.split import run_split, split_of
from roboforge.importer.parsers.summaries import is_summary_json, parse_summary_json, parse_thresholds_yaml

from .conftest import RESULT_MD


def test_number_cells():
    assert numbers_in_cell("12.5 mm") == [(12.5, "12.5", "mm")]
    assert [n[0] for n in numbers_in_cell("83 / 57 / 43 %")] == [83, 57, 43]
    assert numbers_in_cell("**0.41 m/s**")[0][:2] == (0.41, "0.41")
    assert numbers_in_cell("2/3") is not None
    assert numbers_in_cell("mean 3.2 (range 2.8-3.7)") is not None
    assert numbers_in_cell("picked the red cube 3 times") is None  # prose
    assert numbers_in_cell("results/claw/20261128_051223") is None  # path / id
    assert numbers_in_cell("INC-2026-11-29-08") is None
    assert numbers_in_cell("") is None and numbers_in_cell("n/a") is None


def test_split_keywords():
    assert split_of("Held-out v3 (box (-1.7, -0.8))") == "heldout"
    assert split_of("2026-12-02_redteam_heldout_v2.md") == "heldout"
    assert split_of("Dev run (dev scenario)") == "dev"
    assert split_of("practice run 1 (NOT judged)") == "practice"
    assert split_of("claw dev run with the new logging + held-out claw v3") == "mixed"
    assert split_of("Gazebo batch") is None
    assert split_of("device driver") is None  # "dev" must be a word
    assert run_split("x.md", "title", set())[0] == "unknown"
    assert run_split("x.md", "title", {"dev", "heldout"})[0] == "mixed"


def test_comparator_only_when_unambiguous():
    assert infer_comparator(0.0037, 0.02, True) == "<="
    assert infer_comparator(0.41, 0.3, False) == "<="
    assert infer_comparator(0, 1, False) == ">="
    assert infer_comparator(0, 0, True) is None  # equal: both comparators reproduce it
    assert infer_comparator(1, 2, None) is None


def test_results_md_check_table_and_verdicts():
    run = parse_results_md(RESULT_MD, "docs/results/2026-11-29_claw.md")
    assert run.title == "claw_mission: **FAIL** (Gazebo)"
    assert run.verdict == "FAIL" and run.verdict_line == 1
    assert run.split == "heldout"
    checks = {r.name: r for r in run.results if r.kind == "check"}
    lo = checks["landing_offset_m"]
    assert (lo.value, lo.value_text, lo.unit, lo.threshold, lo.ok, lo.comparator) == (
        0.0037,
        "0.0037",
        "m",
        0.02,
        True,
        "<=",
    )
    assert lo.line == 7 and lo.quote.startswith("| landing_offset_m") and lo.split == "heldout"
    tv = checks["touchdown_vz_mps"]
    assert tv.ok is False and tv.comparator == "<="
    verdict = [r for r in run.results if r.kind == "verdict"]
    assert len(verdict) == 1 and verdict[0].value == 2 and verdict[0].unit == "of 3" and verdict[0].line == 3


def test_results_md_generic_table_skips_prose_and_tracks_sections():
    md = """# Batch

## Dev run
| try | result | landing | dir |
|---|---|---|---|
| 1 | PASS | 3.7 mm | `20261129_145426` |
| 2 | FAIL: box lost at takeoff | 2.8 mm | `20261129_145739` |

## Held-out v3
| metric | value |
|---|---|
| success | 2 / 3 |
"""
    run = parse_results_md(md, "docs/results/batch.md")
    by = {(r.name, r.value): r for r in run.results}
    assert ("1 / landing", 3.7) in by and by[("1 / landing", 3.7)].split == "dev"
    assert by[("2 / landing", 2.8)].line == 7
    assert all("dir" not in r.name and "result" not in r.name for r in run.results)  # ids + prose skipped
    succ = [r for r in run.results if r.name.startswith("success")]
    assert [r.value for r in succ] == [2, 3] and all(r.split == "heldout" for r in succ)
    assert run.split == "mixed"


def test_json_leaves_have_lines():
    text = '{\n  "can": {\n    "tries": 3,\n    "success": 2,\n    "pass": true\n  },\n  "xs": [1.5, -2e-3]\n}\n'
    leaves = numeric_leaves(text)
    assert [x[:4] for x in leaves] == [
        ("can.tries", 3.0, "3", 3),
        ("can.success", 2.0, "2", 4),
        ("xs[0]", 1.5, "1.5", 7),
        ("xs[1]", -0.002, "-2e-3", 7),
    ]
    assert [x[4] for x in leaves] == [13, 15, 9, 14]  # 0-based column of each token
    run = parse_summary_json(text, "docs/results/data/grasp/summary.json")
    assert run.verdict == "can.pass = True" and run.results[1].quote.strip() == '"success": 2,'


def test_summary_name_filter():
    assert is_summary_json("docs/results/data/grasp_test/all5x3/summary.json")
    assert is_summary_json("docs/results/data/walk_s4/step1_mock/result.json")
    assert is_summary_json("docs/results/data/x/run2_summary.json")
    assert not is_summary_json("docs/results/data/x/probe.json")


def test_thresholds_yaml_lines():
    text = "# header\nfall:\n  max_falls: 0\n  model: g1.xml\n  tilt_rad: 0.9   # comment\nlist: [1, 2]\n"
    got = parse_thresholds_yaml(text)
    assert [(k, v, t, ln) for k, v, t, ln, _c, _q in got] == [
        ("fall.max_falls", 0.0, "0", 3),
        ("fall.tilt_rad", 0.9, "0.9", 5),
        ("list[0]", 1.0, "1", 6),
        ("list[1]", 2.0, "2", 6),
    ]


def test_incident_shapes_and_status():
    recs = [
        {
            "id": "INC-20261114-01",
            "date": "2026-11-14",
            "robot": "r",
            "env": "mujoco",
            "symptom": "s",
            "logs": [],
            "root_cause": "rc",
            "evidence": [{"file": "a", "at_commit": "c", "line": 3, "text": "t"}],
            "evidence_status": "full",
            "fix_commit": ["89f52cd"],
            "test_added": None,
            "source": "x",
        },
        {
            "id": "INC-2026-11-27-10",
            "date": "2026-11-27T07:49Z",
            "robot": "r",
            "symptom": "s",
            "logs": ["l"],
            "root_cause": "PARTIAL: maybe",
            "evidence": {"status": "complete", "lines": ["e1", "e2"]},
            "fix_commit": "this commit",
            "test_added": "t",
        },
        {
            "id": "INC-0001",
            "date": "2026-11-27",
            "robot": "r",
            "symptom": "s",
            "logs": [],
            "root_cause": "rc",
            "evidence": "summary.txt line 3",
            "fix_commit": "846f427",
            "test_added": "t",
            "decision": "d",
        },
        {
            "id": "INC-0002",
            "date": "2026-11-28",
            "symptom": "s",
            "root_cause": "NOT CONFIRMED. stall",
            "evidence": "partial: x",
        },
    ]
    text = "\n".join(json.dumps(r) for r in recs) + "\n{broken\n"
    incs, errors = parse_incidents(text)
    assert [i.root_cause_status for i in incs] == ["confirmed", "partial", "unstated", "not_confirmed"]
    assert incs[0].fix_commits == ["89f52cd"] and incs[0].evidence[0]["line"] == 3
    assert incs[1].date.isoformat() == "2026-11-27" and incs[1].evidence == [{"text": "e1"}, {"text": "e2"}]
    assert incs[2].extra_keys == ["decision"] and incs[2].line == 3
    assert errors == [(5, "bad JSON: Expecting property name enclosed in double quotes")]


def test_single_line_json_quotes_are_bounded_windows():
    """RF-INC-0001: a 1.5 MB one-line summary.json made every quote 1.5 MB (Postgres OOM-killed on insert)."""
    big = '{"thresholds": {"a": 120, "b": 45}, "ticks": [' + ", ".join(f'{{"t": {i}.5}}' for i in range(20000)) + "]}"
    run = parse_summary_json(big, "docs/results/data/x/summary.json")
    assert len(big) > 200_000 and run.results
    for r in run.results:
        assert len(r.quote) <= QUOTE_MAX
        assert big[r.quote_col : r.quote_col + len(r.quote)] == r.quote and r.value_text in r.quote
    assert run.results[0].quote_col == 0 or "120" in run.results[0].quote


def test_quote_window_helper():
    line = "x" * 1000 + " 12.5 mm " + "y" * 1000
    col, q = quote_window(line, line.index("12.5"), "12.5")
    assert "12.5" in q and len(q) <= QUOTE_MAX and line[col : col + len(q)] == q
    assert quote_window("| a | 3 |", 6, "3") == (0, "| a | 3 |")  # short line: whole line
