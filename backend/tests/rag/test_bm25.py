"""S5 retrieval pieces without a DB: tokenizer, BM25, reciprocal rank fusion, project names."""

import pytest

from roboforge.rag.aliases import projects_named
from roboforge.rag.bm25 import BM25, tokenize
from roboforge.rag.retrieve import rrf


def test_tokenize_keeps_identifiers_and_numbers_and_their_parts():
    t = tokenize("det_v1_s reached mAP50 0.916; see INC-0093 and 3/3 PASS")
    for tok in ("det_v1_s", "det", "v1", "0.916", "inc-0093", "0093", "map50", "3", "pass"):
        assert tok in t, tok
    assert "the" not in tokenize("the robot and the box")


def test_bm25_prefers_rare_terms_and_short_docs():
    docs = [
        "the robot walked to the box and the robot stopped",
        "claw takeoff slip: the box slipped at takeoff",
        "robot " * 50 + "takeoff",
    ]
    bm = BM25(docs)
    hits = bm.search("takeoff slip", k=3)
    assert hits[0][0] == 1 and hits[0][1] > hits[1][1] > 0
    assert bm.search("", k=3) == [] and bm.search("zebra", k=3) == []
    assert [i for i, _ in bm.search("robot", k=3, allowed={0})] == [0]


def test_bm25_scores_match_the_okapi_formula():
    import math

    bm = BM25(["x b", "x c c"], k1=1.2, b=0.75)
    [(i, s)] = bm.search("b", k=1)
    idf = math.log(1 + (2 - 1 + 0.5) / (1 + 0.5))
    tf, dl, avg = 1, 2, 2.5
    assert i == 0 and s == pytest.approx(idf * tf * 2.2 / (tf + 1.2 * (1 - 0.75 + 0.75 * dl / avg)))


def test_rrf_sums_reciprocal_ranks():
    fused = rrf([[10, 20, 30], [20, 40]], k=60)
    assert [d for d, _ in fused][:2] == [20, 10]
    assert dict(fused)[20] == pytest.approx(1 / 62 + 1 / 61)
    assert dict(fused)[40] == pytest.approx(1 / 62)


@pytest.mark.parametrize(
    "q,expected",
    [
        ("Why did Gurdy 4.0 fail the claw mission?", {"gurdy4"}),
        ("what did gurdy4 measure", {"gurdy4"}),
        ("the humanoid's display_world run", {"humanoid"}),
        ("humanoid2 practice run", {"humanoid2"}),
        ("Humanoid 2 walking", {"humanoid2"}),
        ("Compare Gurdy 2.0 with Gurdy 3.0", {"gurdy2", "gurdy3"}),
        ("which projects had a takeoff failure?", None),
    ],
)
def test_project_names(q, expected):
    assert projects_named(q) == expected
