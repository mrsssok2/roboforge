"""gurdy2 'test split / test set' is a dataset split, not held-out (user decision 2026-12-10; flag dataset_test_split,
project option dataset_test_split). Plus: '#' lines inside fenced code blocks are not headings (RF-INC-0004)."""

from dataclasses import replace

from repo_fixtures import REPO_ROOT, git, make_project, write
from sqlalchemy import select

from roboforge.importer.config import ProjectCfg, load_import_config
from roboforge.importer.dataset_split import (
    decide_test_split,
    heldout_only_from_test_wording,
    preamble_test,
    rows_saying_test,
    says_test,
    title_of,
)
from roboforge.importer.parsers.markdown import parse_results_md
from roboforge.importer.run import import_project
from roboforge.importer.split_refs import link_refs
from roboforge.models import Project, Result, Run

# real gurdy2 sentences (committed), used as cases
TABLE = "| m | v |\n|---|---|\n| mAP50 | 0.916 |\n"
DETECTOR = (
    "# Phase 4 detector\n\nAll numbers below are on the **held-out test split** (314 images).\n\n## Accuracy\n" + TABLE
)
C_V2 = "# Phase 4c v2\n\nmodel notes\nTest splits, score >= 0.35, IoU 0.5. Full tables: `x.md`.\n\n" + TABLE
BASELINE = "# Phase 5 — test set v1 and keyword baseline\n\nDate 2026-11-17.\n\n## Keyword baseline\n" + TABLE
DATAGEN = (
    "# Phase 5.4 — SFT data generator\n\n## How it works\ntext\n\n## Held out from the test set (and how strictly)\n"
    "Any dialogue equal to a test-set utterance is dropped.\n\n## Stage A result\n"
    "| a | b |\n|---|---|\n| dialogues | 7486 |\n"
)
OOD = (
    "# Phase 5: out-of-distribution eval\n\nRun on the mock world, 40 cases.\n\n## Result\n| a | b |\n|---|---|\n"
    "| sft | 26 |\n\nFor comparison, on the in-distribution v1 test set the same models score 94 / 59 / 55.\n"
)
RUNBOOK = (
    "# Phase 4 — run commands\n\nStatus: commands only.\n\n```bash\n# 4. mAP on the held-out test scenes + FPS\n"
    "python eval.py\n```\n\n## Numbers\n| a | b |\n|---|---|\n| fps | 35 |\n"
)
README = (
    "# gurdy2\n## Headline results\n| Area | Result | Details |\n|---|---|---|\n"
    "| LLM brain, 40 unseen phrasings | 72.5 % (test set written by an AI assistant) "
    "| [OOD eval](docs/results/sft_v2.md) |\n"
    "| Voice | WER 3.7 % | [voice](docs/results/voice.md) |\n"
)


def test_says_test_word_forms_and_negation():
    assert says_test("on the **held-out test split**") and says_test("Test splits, score >= 0.35")
    assert says_test("the 100-command test set") and says_test("evaluate on BOTH test-splits")
    assert not says_test("`brain/eval/testset_v1.yaml`") and not says_test("unit tests pass")
    assert not says_test("not on the test set") and not says_test("test_split.py")


def test_title_and_preamble_scope():
    assert title_of(BASELINE) == "Phase 5 — test set v1 and keyword baseline"
    assert title_of(RUNBOOK) == "Phase 4 — run commands"  # the fenced '# 4. ...' is not the title
    assert preamble_test(DETECTOR)[0] == 3
    assert preamble_test(C_V2)[0] == 4
    assert preamble_test(OOD) is None  # 'on the ... test set' is after a heading and a comparison
    assert preamble_test("# T\n\ntrain / val / test split by template and by world.\n") is None  # mention, not scope


def test_decide_order_title_preamble_link():
    assert decide_test_split(BASELINE, [])[0] == "title"
    src, reason = decide_test_split(DETECTOR, [])
    assert src == "preamble" and "line 3" in reason and "held-out test split" in reason
    assert decide_test_split(OOD, []) is None
    src, reason = decide_test_split(None, [("README.md", 5, "LLM brain ... (test set written by an AI assistant)")])
    assert src == "link" and "README.md:5" in reason


def test_heldout_only_from_test_wording():
    assert heldout_only_from_test_wording(DATAGEN) == "Held out from the test set (and how strictly)"
    assert heldout_only_from_test_wording("# T\n## Held-out v3\n## Held out from the test set\n") is None
    assert heldout_only_from_test_wording(BASELINE) is None


def test_rows_saying_test_from_link_rows():
    rows = rows_saying_test({"README.md": README}, {"docs/results/sft_v2.md", "docs/results/voice.md"})
    assert list(rows) == ["docs/results/sft_v2.md"] and rows["docs/results/sft_v2.md"][0][:2] == ("README.md", 5)


def test_fenced_hash_lines_are_not_headings():
    run = parse_results_md(RUNBOOK, "docs/results/phase4_runbook.md")
    assert run.split == "unknown" and run.title == "Phase 4 — run commands"
    refs = link_refs({"R.md": "# R\n```\n# held-out runs\n```\n- [x](a.md)\n"}, {"a.md"})
    assert refs["a.md"][0].split is None


def setup(tmp_path, option=True):
    repo = make_project(tmp_path, "g2")
    for name, text in (
        ("phase4_detector.md", DETECTOR),
        ("phase4c_v2.md", C_V2),
        ("phase5_eval_baseline.md", BASELINE),
        ("phase5_datagen.md", DATAGEN),
        ("phase5_eval_ood.md", OOD),
        ("phase4_runbook.md", RUNBOOK),
    ):
        write(repo, f"docs/results/{name}", text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "x")
    cfg = load_import_config(REPO_ROOT / "config/import.yaml")
    return replace(cfg, projects={"g2": ProjectCfg("g2", repo, "main", dataset_test_split=option)})


def runs(session):
    return {r.name.split("/")[-1]: r for r in session.scalars(select(Run).join(Project).where(Project.name == "g2"))}


def result_splits(session, run):
    return {s for (s,) in session.execute(select(Result.split).where(Result.run_id == run.id))}


def test_import_flag_on(session, tmp_path, flags_on):
    flags_on("split_refs", "dataset_test_split")
    cfg = setup(tmp_path)
    out = import_project(session, cfg, cfg.projects["g2"])
    r = runs(session)
    for name, src in (
        ("phase4_detector.md", "preamble"),
        ("phase4c_v2.md", "preamble"),
        ("phase5_eval_baseline.md", "title"),
    ):
        assert (r[name].split, r[name].split_source) == ("test_split", src), name
        assert result_splits(session, r[name]) == {"test_split"}, name
    dg = r["phase5_datagen.md"]
    assert dg.split == "unknown" and "Held out from the test set" in dg.split_reason
    assert result_splits(session, dg) == {"unknown"}
    assert r["phase5_eval_ood.md"].split == "unknown"
    assert r["phase4_runbook.md"].split == "unknown"  # fenced comment is not a heading
    assert out["dataset_test_split"] == {"preamble": 2, "title": 1, "withdrawn": 1}


def test_import_flag_off_or_project_not_opted_in(session, tmp_path, flags_on):
    flags_on("split_refs")
    cfg = setup(tmp_path)
    import_project(session, cfg, cfg.projects["g2"])
    r = runs(session)
    assert r["phase4_detector.md"].split == "heldout" and r["phase5_datagen.md"].split == "heldout"


def test_import_project_not_opted_in(session, tmp_path, flags_on):
    flags_on("split_refs", "dataset_test_split")
    cfg = setup(tmp_path, option=False)
    import_project(session, cfg, cfg.projects["g2"])
    assert runs(session)["phase4_detector.md"].split == "heldout"
