"""S5 generation flow with a fake LLM: citations mapped to provenance, guard retry, refusals, gate, cache."""
import json

import pytest

from roboforge.embed.embedder import HashEmbedder
from roboforge.models import LlmOutput
from roboforge.rag.answer import NOT_FOUND, Answerer, Gate
from roboforge.rag.retrieve import ChunkIndex

from .test_retrieve import corpus

E = HashEmbedder()
Q = "How many held-out v3 claw tries passed in Gurdy 4.0?"


class FakeLLM:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, messages, seed):
        self.calls.append(messages)
        r = self.replies.pop(0)
        if isinstance(r, dict) and "error" in r:
            return r
        return {"ok": True, "message": r if isinstance(r, str) else json.dumps(r), "timings": {"wall_s": 1.0}}


OPEN = Gate(0.0, 0.0)


def ans(session, llm, gate=OPEN, cache=False):
    corpus(session)
    return Answerer(llm, model="qwen2.5:7b", seed=1, gate=gate, cache=cache).answer(
        session, ChunkIndex.load(session), Q, E
    )


def test_happy_path_maps_citations_to_provenance(session):
    llm = FakeLLM({"found": True, "answer": "Held-out v3 passed 2 / 3 tries [S1].", "citations": ["S1"]})
    out = ans(session, llm)
    assert out["found"] and out["answer"] == "Held-out v3 passed 2 / 3 tries [S1]."
    [c] = out["cited"]
    assert (c["id"], c["project"], c["path"], c["line_start"], c["split"]) == (
        "S1",
        "gurdy4",
        "docs/results/claw_v3.md",
        13,
        "heldout",
    )
    assert out["guard"] == {"ok": True, "retried": False, "violations": []} and len(llm.calls) == 1
    prompt = llm.calls[0][-1]["content"]
    assert "[S1] gurdy4 docs/results/claw_v3.md:13-15" in prompt and "split heldout" in prompt and Q in prompt


def test_invented_number_is_retried_with_the_violations(session):
    llm = FakeLLM(
        {"found": True, "answer": "It passed 3 / 3 tries [S1].", "citations": ["S1"]},
        {"found": True, "answer": "It passed 2 / 3 tries [S1].", "citations": ["S1"]},
    )
    out = ans(session, llm)
    assert out["found"] and out["guard"]["retried"] and len(llm.calls) == 2
    assert "3" in llm.calls[1][-1]["content"] and "not in" in llm.calls[1][-1]["content"]


def test_still_invented_after_retry_is_not_found_with_report(session):
    bad = {"found": True, "answer": "It passed 3 / 3 tries [S1].", "citations": ["S1"]}
    out = ans(session, FakeLLM(bad, bad))
    assert not out["found"] and out["answer"] == NOT_FOUND and out["reason"] == "guard"
    assert out["guard"]["violations"]


def test_model_says_not_found(session):
    out = ans(session, FakeLLM({"found": False, "answer": "NOT_FOUND", "citations": []}))
    assert (out["found"], out["answer"], out["reason"]) == (False, NOT_FOUND, "llm")


def test_weak_retrieval_never_calls_the_llm(session):
    llm = FakeLLM()
    out = ans(session, llm, gate=Gate(cosine_min=0.99, bm25_min=1e9))
    assert (out["found"], out["reason"]) == (False, "weak_retrieval") and llm.calls == []


def test_gpu_busy_is_passed_through(session):
    out = ans(session, FakeLLM({"ok": False, "error": "gpu_busy", "message": "GPU busy (held by humanoid:train)"}))
    assert out == {
        "found": False,
        "error": "gpu_busy",
        "message": "GPU busy (held by humanoid:train)",
        "answer": None,
        "reason": "error",
    }


def test_broken_json_counts_as_a_violation(session):
    out = ans(session, FakeLLM("not json at all", {"found": True, "answer": "2 / 3 [S1].", "citations": ["S1"]}))
    assert out["found"] and out["guard"]["retried"]


def test_cache_reuses_the_same_call(session):
    reply = {"found": True, "answer": "Held-out v3 passed 2 / 3 tries [S1].", "citations": ["S1"]}
    llm = FakeLLM(reply)
    first = ans(session, llm, cache=True)
    second = Answerer(llm, model="qwen2.5:7b", seed=1, gate=Gate(0.0, 0.0), cache=True).answer(
        session, ChunkIndex.load(session), Q, E
    )
    assert first["answer"] == second["answer"] and len(llm.calls) == 1 and second["cached"]
    assert session.query(LlmOutput).count() == 1


def test_sentence_shape_gets_inline_citations(session):
    from roboforge.rag.answer import assemble, format_for

    reply = {
        "found": True,
        "sentences": [
            {"text": "Held-out v3 passed 2 / 3 tries.", "sources": ["S1"]},
            {"text": "The claw slipped at takeoff [S1]", "sources": ["S1", "S2"]},
        ],
    }
    assert assemble(reply) == "Held-out v3 passed 2 / 3 tries [S1]. The claw slipped at takeoff [S1][S2]."
    out = ans(session, FakeLLM({"found": True, "sentences": reply["sentences"][:1]}))
    assert out["found"] and out["answer"] == "Held-out v3 passed 2 / 3 tries [S1]."
    f = format_for(3)
    assert f["properties"]["sentences"]["items"]["properties"]["sources"]["items"]["enum"] == ["S1", "S2", "S3"]
    assert f["required"] == ["found", "sentences"]


def test_multi_sentence_item_cites_every_sentence():
    from roboforge.rag.answer import assemble

    reply = {
        "found": True,
        "sentences": [{"text": "Robot: gurdy4. Symptom: refused at 1494 MB. Root cause: RAM.", "sources": ["S1"]}],
    }
    assert assemble(reply) == "Robot: gurdy4 [S1]. Symptom: refused at 1494 MB [S1]. Root cause: RAM [S1]."


@pytest.mark.parametrize(
    "text",
    [
        "The policy is run 3 at 47.3 M steps [S3, S7].",
        "The policy is run 3 at 47.3 M steps (S6).",
        "The policy is run 3 at 47.3 M steps (S1, S2).",
        "The policy is run 3 at 47.3 M steps (S1 and S2).",
        "The policy is run 3 at 47.3 M steps (sources S1, S2).",
        "The policy is run 3 at 47.3 M steps (source: S2).",
        "The policy is run 3 at 47.3 M steps [S1; S2] [S1][S2].",
    ],
)
def test_source_labels_written_in_the_text_are_removed(text):
    """RF-INC-0015: labels the model writes inside the text are dropped; only the "sources" field cites (the server
    never re-attributes: a label in the text never adds a citation)."""
    from roboforge.rag.answer import assemble

    out = assemble({"found": True, "sentences": [{"text": text, "sources": ["S5"]}]})
    assert out == "The policy is run 3 at 47.3 M steps [S5]."


def test_source_like_identifiers_that_are_not_labels_stay():
    from roboforge.rag.answer import assemble

    text = "The S3 world used det_v1_s (S1 run) in room S2B."
    reply = {"found": True, "sentences": [{"text": text, "sources": ["S1"]}]}
    assert assemble(reply) == "The S3 world used det_v1_s (S1 run) in room S2B [S1]."
