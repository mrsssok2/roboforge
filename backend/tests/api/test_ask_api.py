"""S5 Ask API: flags, answer with provenance, GPU busy -> 503, baseline without the LLM."""

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from rag.test_retrieve import corpus

from roboforge.api import ask as ask_api
from roboforge.embed.embedder import HashEmbedder
from roboforge.main import app
from roboforge.rag.answer import Gate
from roboforge.rag.config import load_rag_config

Q = {"question": "How many held-out v3 claw tries passed in Gurdy 4.0?"}


@pytest.fixture
def client(session):
    corpus(session)
    ask_api._index = None
    app.dependency_overrides[ask_api.get_query_embedder] = lambda: HashEmbedder()
    # the real config/rag.yaml thresholds are tuned for bge-small; the hash test embedder scores lower
    real = load_rag_config()
    app.dependency_overrides[ask_api.get_rag_config] = lambda: replace(real, gate=Gate(0.0, 0.0), baseline_bm25_min=0.5)
    yield TestClient(app)
    app.dependency_overrides.clear()
    ask_api._index = None


def llm_replying(reply):
    calls = []

    def call(messages, seed):
        calls.append(messages)
        return reply if "error" in reply else {"ok": True, "message": json.dumps(reply), "timings": {"wall_s": 2.0}}

    return call, calls


def test_flags_gate_the_endpoints(client, flags_on):
    assert client.post("/api/ask", json=Q).status_code == 409
    flags_on("ask_rag")
    assert client.post("/api/ask", json=Q).status_code == 409  # llm_bridge still off
    assert client.post("/api/ask/baseline", json=Q).status_code == 200


def test_answer_with_citation(client, flags_on):
    flags_on("ask_rag", "llm_bridge")
    call, calls = llm_replying({"found": True, "answer": "2 / 3 held-out v3 tries passed [S1].", "citations": ["S1"]})
    app.dependency_overrides[ask_api.get_llm] = lambda: call
    r = client.post("/api/ask", json=Q)
    assert r.status_code == 200, r.text
    out = r.json()
    assert (
        out["found"] and out["cited"][0]["path"] == "docs/results/claw_v3.md" and out["cited"][0]["split"] == "heldout"
    )
    assert out["guard"]["ok"] and out["model"] == "qwen2.5:7b" and len(calls) == 1


def test_gpu_busy_is_503_with_the_holder(client, flags_on):
    flags_on("ask_rag", "llm_bridge")
    call, _ = llm_replying({"ok": False, "error": "gpu_busy", "message": "GPU busy (held by humanoid:train)"})
    app.dependency_overrides[ask_api.get_llm] = lambda: call
    r = client.post("/api/ask", json=Q)
    assert r.status_code == 503 and r.json()["message"] == "GPU busy (held by humanoid:train)"


def test_config_and_validation(client, flags_on):
    flags_on("ask_rag")
    c = client.get("/api/ask/config").json()
    assert c["model"] == "qwen2.5:7b" and len(c["config_sha256"]) == 64
    assert client.post("/api/ask/baseline", json={"question": ""}).status_code == 422
