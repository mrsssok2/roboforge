"""Design 3.3 / decision D1: the denylist blocks suite definitions and ground truth seen in the 2026-12-09 survey;
held-out DATA folders are list-only; held-out REPORTS stay importable. (S1 adds a test that GitReader applies it.)"""

import re

import pytest
import yaml

DENIED = [
    "brain/eval/blind/vln_blind_v3.yaml",
    "brain/eval/blind/vla_grasp_v1.yaml",
    "ros2_ws/src/gurdy4_modes/config/redteam_flight_heldout_v9.yaml",
    "docs/data/lab4_air/lab4_air_gt.json",
    "src/humanoid_rl/eval/walk_heldout.yaml",
    "src/humanoid_rl/eval/walk_heldout_v2.yaml",
    "src/humanoid_rl/eval/heldout_pins.yaml",
    "docs/redteam_heldout_v2_brief.md",
    "docs/walk_heldout_v2_brief.md",
    "docs/vla_grasp_heldout_format.md",
    "src/humanoid_brain/suites/dev_commands.yaml",
]
HELDOUT_DATA = [
    "docs/results/data/vln_blind_v1/episodes/e1.json",
    "docs/results/data/vla_heldout_v1/vla_r1/tries.jsonl",
]
IMPORTABLE = [
    "docs/results/2026-11-29b_claw_dev_and_heldout_v3.md",
    "docs/results/2026-12-02_redteam_heldout_v2.md",
    "docs/incidents/incidents.jsonl",
    "docs/walk_policy_thresholds.yaml",
]


@pytest.fixture
def cfg(repo):
    return yaml.safe_load((repo / "config/import.yaml").read_text())


def _match(patterns, path):
    return any(re.search(p, path) for p in patterns)


@pytest.mark.parametrize("path", DENIED)
def test_suite_files_denied(cfg, path):
    assert _match(cfg["deny"], path)


@pytest.mark.parametrize("path", HELDOUT_DATA)
def test_heldout_data_list_only(cfg, path):
    assert _match(cfg["deny"] + cfg["heldout_data"], path)


@pytest.mark.parametrize("path", IMPORTABLE)
def test_reports_not_denied(cfg, path):
    assert not _match(cfg["deny"] + cfg["heldout_data"], path)


def test_projects_default_branches(cfg):
    assert {p: v["branch"] for p, v in cfg["projects"].items()} == {
        "gurdy2": "main",
        "gurdy3": "main",
        "gurdy4": "master",
        "humanoid": "master",
        "humanoid2": "master",
    }
