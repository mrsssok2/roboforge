"""S5 eval runner: question loading, held-out refusals (temp files only, never eval/heldout/), a dev run end to end."""

import hashlib
import json

import pytest

from roboforge.embed.embedder import HashEmbedder
from roboforge.rag import evalrun
from roboforge.rag.answer import Gate

from .test_retrieve import corpus


def write_set(tmp_path, rows, name="qs.jsonl"):
    p = tmp_path / name
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return p


Q1 = {
    "id": "D001",
    "question": "How many held-out v3 claw tries passed in Gurdy 4.0?",
    "answerable": True,
    "must_include": [{"type": "number", "value": 2, "tolerance": 0}],
    "gold_sources": [{"project": "gurdy4", "path": "docs/results/claw_v3.md", "lines": "13"}],
}
Q2 = {"id": "D002", "question": "zebra giraffe telescope", "answerable": False, "must_include": [], "gold_sources": []}


def test_load_rejects_bad_rows(tmp_path):
    assert [q["id"] for q in evalrun.load_questions(write_set(tmp_path, [Q1, Q2]))] == ["D001", "D002"]
    with pytest.raises(ValueError, match="duplicate"):
        evalrun.load_questions(write_set(tmp_path, [Q1, Q1]))
    with pytest.raises(ValueError, match="unanswerable"):
        evalrun.load_questions(write_set(tmp_path, [{**Q2, "must_include": Q1["must_include"]}]))


def test_heldout_refuses_without_pins_freeze_and_stage(tmp_path, monkeypatch):
    qs = write_set(tmp_path, [Q1], "rag_questions_v1.jsonl")
    cfg = tmp_path / "rag.yaml"
    cfg.write_text("model: x\n")
    pins = tmp_path / "PINS"
    pins.write_text(f"{'0' * 64}  eval/heldout/rag_questions_v1.jsonl\n")
    frozen = tmp_path / "rag.frozen"
    monkeypatch.delenv("ROBOFORGE_HELDOUT_STAGE", raising=False)
    with pytest.raises(evalrun.Refused, match="S7"):
        evalrun.check_heldout(qs, pins, cfg, frozen)
    monkeypatch.setenv("ROBOFORGE_HELDOUT_STAGE", "S7")
    with pytest.raises(evalrun.Refused, match="sha256"):
        evalrun.check_heldout(qs, pins, cfg, frozen)
    pins.write_text(f"{hashlib.sha256(qs.read_bytes()).hexdigest()}  eval/heldout/rag_questions_v1.jsonl\n")
    with pytest.raises(evalrun.Refused, match="frozen"):
        evalrun.check_heldout(qs, pins, cfg, frozen)
    frozen.write_text(hashlib.sha256(b"other").hexdigest() + "\n")
    with pytest.raises(evalrun.Refused, match="changed"):
        evalrun.check_heldout(qs, pins, cfg, frozen)
    frozen.write_text(hashlib.sha256(cfg.read_bytes()).hexdigest() + "\n")
    evalrun.check_heldout(qs, pins, cfg, frozen)


def test_dev_run_scores_rag_and_baseline(session, tmp_path):
    corpus(session)
    qs = evalrun.load_questions(write_set(tmp_path, [Q1, Q2]))

    def llm(messages, seed):
        prompt = messages[-1]["content"]
        reply = (
            {"found": True, "answer": "2 / 3 held-out v3 tries passed [S1].", "citations": ["S1"]}
            if "Question: How many" in prompt
            else {"found": False, "answer": "", "citations": []}
        )
        return {"ok": True, "message": json.dumps(reply), "timings": {"wall_s": 1.0}}

    res = evalrun.run(
        session,
        qs,
        HashEmbedder(),
        llm=llm,
        model="m",
        seed=1,
        gate=Gate(0.0, 0.0),
        k=8,
        baseline_threshold=0.5,
        baseline_k=3,
    )
    assert res["rag"]["summary"]["answer_accuracy"]["k"] == 1
    assert res["rag"]["summary"]["refusal_correctness"] == {"k": 2, "n": 2, "rate": 1.0}
    assert res["baseline"]["summary"]["refusal_correctness"]["k"] == 2
    assert [r["id"] for r in res["rag"]["rows"]] == ["D001", "D002"]
    assert res["rag"]["rows"][0]["output"]["cited"][0]["path"] == "docs/results/claw_v3.md"


def test_retrieval_scores_only(session, tmp_path):
    corpus(session)
    qs = evalrun.load_questions(write_set(tmp_path, [Q1, Q2]))
    rows = evalrun.retrieval_scores(session, qs, HashEmbedder())
    assert [r["id"] for r in rows] == ["D001", "D002"] and rows[0]["gold_rank"] == 1 and rows[1]["gold_rank"] is None
    assert rows[0]["top_bm25"] > rows[1]["top_bm25"]


def test_seeds_run_in_one_batch(session, tmp_path, monkeypatch):
    """--seeds 1,2,3: ONE bridge batch (lock taken once), one run file per seed, each with its own seed."""
    import roboforge.llm.client as client_mod

    corpus(session)
    qs = write_set(tmp_path, [Q1, Q2], "dev.jsonl")
    batches, seeds_seen = [], []

    class FakeClient:
        def batch(self, owner, model, timeout=60):
            from contextlib import contextmanager

            @contextmanager
            def cm():
                batches.append(owner)

                class B:
                    def generate(self, messages, seed=None, temperature=0.2, fmt=None):
                        seeds_seen.append(seed)
                        reply = {"found": False, "sentences": []}
                        return {"ok": True, "message": json.dumps(reply), "timings": {"wall_s": 0.1}}

                yield B()

            return cm()

    monkeypatch.setattr(client_mod, "BridgeClient", FakeClient)
    monkeypatch.setenv("ROBOFORGE_EMBEDDER", "hash")
    from roboforge.embed import jobs

    jobs.get_embedder.cache_clear()
    out = tmp_path / "out"
    assert evalrun.main(["dev", str(qs), "--out", str(out), "--seeds", "1,2,3"]) == 0
    jobs.get_embedder.cache_clear()
    assert batches == ["roboforge:eval-dev"]
    assert sorted(p.name for p in out.iterdir()) == ["run_seed1.json", "run_seed2.json", "run_seed3.json"]
    assert [json.loads((out / f"run_seed{s}.json").read_text())["meta"]["seed"] for s in (1, 2, 3)] == [1, 2, 3]
    assert set(seeds_seen) <= {1, 2, 3}
