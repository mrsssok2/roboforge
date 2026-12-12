"""S5 eval scoring (format: docs/rag_heldout_format.md). Synthetic questions only; eval/heldout/ is never read."""

import pytest

from roboforge.rag.score import aggregate, numbers_of, parse_lines, score_one

ANS_Q = {
    "id": "D1",
    "question": "q",
    "answerable": True,
    "must_include": [
        {"type": "number", "value": 2, "tolerance": 0},
        {"type": "fact", "text": "held-out", "alternatives": ["heldout"]},
    ],
    "gold_sources": [{"project": "gurdy4", "path": "docs/r.md", "lines": "10-14"}],
}
UNANS_Q = {"id": "D2", "question": "q", "answerable": False, "must_include": [], "gold_sources": []}


def src(path="docs/r.md", project="gurdy4", lines=(12, 13), text="Held-out v3: 2 / 3 PASS", also_in=()):
    return {
        "project": project,
        "path": path,
        "line_start": lines[0],
        "line_end": lines[1],
        "text": text,
        "also_in": list(also_in),
    }


def test_parse_lines():
    assert parse_lines("10-14") == [(10, 14)] and parse_lines("6, 99") == [(6, 6), (99, 99)] and parse_lines(None) == []


def test_numbers_of_reads_fractions_and_thousands():
    assert numbers_of("2 / 3 PASS, 27,547 results, 72.5 %, INC-0093") == [2.0, 3.0, 27547.0, 72.5, 93.0]


def test_correct_answer_with_gold_citation():
    r = score_one(ANS_Q, {"found": True, "answer": "The held-out run passed 2 / 3 [S1].", "cited": [src()]})
    assert r == {
        "id": "D1",
        "answerable": True,
        "found": True,
        "refusal_ok": True,
        "answer_ok": True,
        "missing": [],
        "citation_ok": True,
        "citation_precision": 1.0,
        "hallucinated": [],
        "latency_s": None,
    }


def test_wrong_number_missing_fact_wrong_citation_hallucination():
    r = score_one(
        ANS_Q, {"found": True, "answer": "It passed 3 / 3 [S1].", "cited": [src(path="docs/other.md", text="3 tries")]}
    )
    assert not r["answer_ok"] and len(r["missing"]) == 2
    assert not r["citation_ok"] and r["citation_precision"] == 0.0
    assert r["hallucinated"] == ["3/3"]


def test_citation_line_overlap_and_inherited_copy():
    far = score_one(ANS_Q, {"found": True, "answer": "held-out 2 [S1].", "cited": [src(lines=(40, 50))]})
    assert not far["citation_ok"]
    q = {**ANS_Q, "gold_sources": [{"project": "humanoid2", "path": "docs/r.md"}]}
    inh = score_one(
        q, {"found": True, "answer": "held-out 2 [S1].", "cited": [src(project="humanoid", also_in=["humanoid2"])]}
    )
    assert inh["citation_ok"]


def test_refusals():
    assert score_one(UNANS_Q, {"found": False, "answer": "not found in the sources", "cited": []})["refusal_ok"]
    bad = score_one(UNANS_Q, {"found": True, "answer": "It was 5 [S1].", "cited": [src(text="5")]})
    assert not bad["refusal_ok"] and bad["answer_ok"] is None
    miss = score_one(ANS_Q, {"found": False, "answer": "not found in the sources", "cited": []})
    assert not miss["refusal_ok"] and miss["answer_ok"] is False and miss["citation_ok"] is False


def test_aggregate_counts_every_question():
    rows = [
        score_one(ANS_Q, {"found": True, "answer": "held-out 2 / 3 [S1].", "cited": [src()], "latency_s": 2.0}),
        score_one(ANS_Q, {"found": False, "answer": "not found in the sources", "cited": [], "latency_s": 1.0}),
        score_one(UNANS_Q, {"found": False, "answer": "x", "cited": [], "latency_s": 0.5}),
        score_one(UNANS_Q, {"found": True, "answer": "It was 9 [S1].", "cited": [src(text="7")], "latency_s": 4.0}),
    ]
    a = aggregate(rows)
    assert a["n"] == 4 and a["answerable"] == 2 and a["unanswerable"] == 2
    assert a["answer_accuracy"] == {"k": 1, "n": 2, "rate": 0.5}
    assert a["citation_accuracy"] == {"k": 1, "n": 2, "rate": 0.5}
    assert a["refusal_correctness"] == {"k": 2, "n": 4, "rate": 0.5}
    assert a["hallucination_rate"] == {"k": 1, "n": 2, "rate": 0.5}  # over answers given (found)
    assert a["false_refusals"] == 1 and a["answered_unanswerable"] == 1
    assert a["latency_s"] == {"mean": pytest.approx(1.875), "median": 1.5, "max": 4.0}


def test_project_names_are_not_hallucinated_numbers():
    q = {**ANS_Q, "must_include": []}
    r = score_one(q, {"found": True, "answer": "Gurdy 4.0 passed 2 / 3 held-out [S1].", "cited": [src()]})
    assert r["hallucinated"] == []  # same name rule as the guard (RF-INC-0008)
    r = score_one(q, {"found": True, "answer": "Gurdy 4.0 passed 9 / 9 [S1].", "cited": [src()]})
    assert r["hallucinated"] == ["9/9"]


def test_question_identifiers_are_not_hallucinations():
    q = {**ANS_Q, "question": "How did the lab4 v3 runs go in Phase 4?", "must_include": []}
    r = score_one(q, {"found": True, "answer": "In lab4 v3 (Phase 4) held-out 2 / 3 passed [S1].", "cited": [src()]})
    assert r["hallucinated"] == []
    r = score_one(q, {"found": True, "answer": "In lab5 2 / 3 passed [S1].", "cited": [src()]})
    assert r["hallucinated"] == ["lab5"]
