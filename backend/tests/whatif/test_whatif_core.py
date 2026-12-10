"""S4 What-if core: condition evaluation, parity gate, labels (pure functions, no DB)."""

import json

import pytest

from roboforge.whatif.core import LABEL, Cond, evaluate_cond, rescore_result_json
from roboforge.whatif.rules import FamilyRules, load_rules

FAMILY = FamilyRules.from_dict(
    "legs",
    {
        "project": "humanoid",
        "path": r"docs/results/data/legs1/[^/]+/result\.json",
        "fixed": ["mode_camera"],
        "rules": [
            {"check": "stand", "conds": [{"value": "max_leg_rad", "cmp": "<=", "threshold": "stand_max_leg_rad"}]},
            {
                "check": "step_(left|right)",
                "conds": [
                    {"value": "lifts", "cmp": ">=", "threshold": "step_min_lifts"},
                    {"value": "vel", "cmp": ">=", "threshold": "swing_min", "sign": {"step_right": -1}},
                ],
            },
            {
                "check": "saved",
                "conds": [{"value": r"re:Saved '[^']+' \(([0-9.]+) s", "cmp": "in", "threshold": "dur_range_s"}],
            },
        ],
    },
)


def result_json(stand=0.01, lifts_l=3, vel_r=-0.2, saved="Saved 'kick' (2.3 s; trimmed)", verdict=None):
    checks = {
        "mode_camera": {"pass": True, "value": "camera"},
        "stand": {"pass": stand <= 0.03, "value": {"max_leg_rad": stand}},
        "step_left": {"pass": lifts_l >= 2, "value": {"lifts": lifts_l, "vel": 0.2}},
        "step_right": {"pass": -vel_r >= 0.01, "value": {"lifts": 3, "vel": vel_r}},
        "saved": {"pass": 1.6 <= float(saved.split("(")[1].split(" ")[0]) <= 2.6, "value": saved},
    }
    v = verdict or ("PASS" if all(c["pass"] for c in checks.values()) else "FAIL")
    th = {"stand_max_leg_rad": 0.03, "step_min_lifts": 2, "swing_min": 0.01, "dur_range_s": [1.6, 2.6], "unused_s": 5}
    return json.dumps({"thresholds": th, "checks": checks, "verdict": v})


@pytest.mark.parametrize(
    ("cmp", "value", "thr", "expected"),
    [
        ("<=", 0.03, 0.03, True),
        ("<", 0.03, 0.03, False),
        (">=", 2, 2, True),
        (">", 2, 2, False),
        ("in", 2.6, [1.6, 2.6], True),
        ("in", 2.7, [1.6, 2.6], False),
        ("==", True, True, True),
    ],
)
def test_evaluate_cond(cmp, value, thr, expected):
    assert evaluate_cond(cmp, value, thr) is expected


@pytest.mark.parametrize(
    ("value", "thr"), [(None, 1.0), (float("inf"), 1.0), ("abc", 1.0), (1.0, None), (float("nan"), 1.0), (2.0, [1.0])]
)
def test_unusable_inputs_are_not_rescorable(value, thr):
    assert evaluate_cond("<=", value, thr) is None or evaluate_cond("in", value, thr) is None


def test_parity_with_original_thresholds_and_whatif():
    out = rescore_result_json(result_json(stand=0.035), FAMILY, overrides={})
    assert out["label"] == LABEL and out["parity"]["ok"], out["parity"]
    assert out["verdict"] == {"original": "FAIL", "rescored": "FAIL"}
    items = {i["key"]: i for i in out["items"]}
    assert items["mode_camera"]["status"] == "fixed" and items["mode_camera"]["rescored"] is True
    assert items["step_right"]["conds"][1]["value"] == pytest.approx(0.2)  # sign applied for step_right
    assert items["saved"]["conds"][0]["value"] == pytest.approx(2.3)
    assert out["unused_thresholds"] == ["unused_s"]
    w = rescore_result_json(result_json(stand=0.035), FAMILY, overrides={"stand_max_leg_rad": 0.04})
    assert w["parity"]["ok"] and w["verdict"]["rescored"] == "PASS"
    assert w["changed"] == {"stand_max_leg_rad": {"original": 0.03, "whatif": 0.04}}
    assert [i["key"] for i in w["items"] if i["flipped"]] == ["stand"]


def test_parity_failure_refuses():
    bad = FamilyRules.from_dict(
        "bad",
        {
            **FAMILY.raw,
            "rules": [
                {"check": "stand", "conds": [{"value": "max_leg_rad", "cmp": ">=", "threshold": "stand_max_leg_rad"}]},
                *FAMILY.raw["rules"][1:],
            ],
        },
    )
    out = rescore_result_json(result_json(), bad, overrides={"stand_max_leg_rad": 1})
    assert not out["parity"]["ok"] and out["parity"]["failures"][0]["item"] == "stand"
    assert out["verdict"]["rescored"] is None and all(i["rescored"] is None for i in out["items"])


def test_uncovered_check_makes_run_not_rescorable():
    d = json.loads(result_json())
    d["checks"]["mystery"] = {"pass": True, "value": 1}
    out = rescore_result_json(json.dumps(d), FAMILY, overrides={})
    assert out["parity"]["ok"] is False
    assert "no rule" in out["parity"]["failures"][0]["reason"]


def test_verdict_must_also_reproduce():
    out = rescore_result_json(result_json(verdict="PASS", stand=0.05), FAMILY, overrides={})
    assert not out["parity"]["ok"] and out["parity"]["failures"][-1]["item"] == "verdict"


def test_unknown_override_rejected():
    with pytest.raises(ValueError, match="unknown threshold"):
        rescore_result_json(result_json(), FAMILY, overrides={"nope": 1})


def test_committed_rules_load():
    rules = load_rules()
    assert {"legs1", "teach1"} <= set(rules)
    assert all(f.project in ("humanoid", "humanoid2") for f in rules.values())


def test_whatif_has_no_project_write_path():
    """design 9.4: the What-if package imports nothing that can touch a project repo."""
    import pathlib

    import roboforge.whatif as pkg

    for f in pathlib.Path(pkg.__file__).parent.glob("*.py"):
        src = f.read_text()
        for banned in ("gitreader", "subprocess", "open(", "write_text", "write_bytes", "os.system"):
            assert banned not in src, (f.name, banned)


def test_cond_dataclass_roundtrip():
    c = Cond.from_dict({"value": "x", "cmp": "<=", "threshold": "t"})
    assert (c.value, c.cmp, c.threshold, c.sign) == ("x", "<=", "t", {})
