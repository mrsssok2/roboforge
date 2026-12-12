"""LLM bridge (S5): the shared GPU lock, keep_alive rules, batch mode, idle reaping, HTTP, stdlib-only."""

import ast
import json
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

from roboforge.llm import bridge as B
from roboforge.llm.client import BridgeClient, BridgeError

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts/gpu_lock.sh"


@pytest.fixture
def lockfile(tmp_path, monkeypatch):
    monkeypatch.setenv("GPU_LOCK", str(tmp_path / "gpu_lock"))
    return tmp_path / "gpu_lock"


def test_lock_session_uses_the_shared_script(lockfile):
    a = B.LockSession("t:a", 5, SCRIPT)
    assert "held by t:a" in B.lock_status(SCRIPT)
    with pytest.raises(B.GpuBusy) as e:
        B.LockSession("t:b", 1, SCRIPT)
    assert "t:a" in str(e.value)
    a.release()
    assert B.lock_status(SCRIPT).startswith("free")
    B.LockSession("t:b", 2, SCRIPT).release()


class Fake:
    def __init__(self, busy=None, fail=False):
        self.events, self.busy, self.fail = [], busy, fail

    def lock(self, owner, timeout):
        if self.busy:
            raise B.GpuBusy(self.busy)
        self.events.append(("lock", owner, timeout))
        fake = self

        class L:
            def release(self):
                fake.events.append(("release", owner))

        return L()

    def chat(self, body):
        self.events.append(("chat", body["model"], body["keep_alive"], body["options"].get("seed")))
        if self.fail:
            raise RuntimeError("ollama down")
        return {"message": {"content": '{"found": false}'}, "total_duration": 2e9, "load_duration": 1e9}

    def stop(self, model):
        self.events.append(("stop", model))


def bridge(fake, **kw):
    return B.Bridge(lock_factory=fake.lock, chat=fake.chat, stop=fake.stop, **kw)


REQ = {"model": "qwen2.5:7b", "messages": [{"role": "user", "content": "q"}], "options": {"seed": 1}}


def test_interactive_lock_keepalive0_stop_release_in_order():
    f = Fake()
    out = bridge(f).generate(REQ)
    assert out["ok"] and out["message"] == '{"found": false}' and out["lock_owner"] == "roboforge:ask"
    assert f.events == [
        ("lock", "roboforge:ask", 20),
        ("chat", "qwen2.5:7b", 0, 1),
        ("stop", "qwen2.5:7b"),
        ("release", "roboforge:ask"),
    ]


def test_interactive_failure_still_stops_and_releases():
    f = Fake(fail=True)
    out = bridge(f).generate(REQ)
    assert not out["ok"] and out["error"] == "llm_error" and "ollama down" in out["message"]
    assert f.events[-2:] == [("stop", "qwen2.5:7b"), ("release", "roboforge:ask")]


def test_interactive_busy_reports_the_holder_and_never_calls_ollama():
    f = Fake(busy="held by humanoid:train (pid 9, since 10:00)")
    out = bridge(f).generate(REQ)
    assert out == {
        "ok": False,
        "error": "gpu_busy",
        "message": "GPU busy (held by humanoid:train (pid 9, since 10:00))",
    }
    assert f.events == []


def test_batch_takes_lock_once_keeps_model_loaded_stops_once():
    f = Fake()
    br = bridge(f)
    bid = br.batch_start("roboforge:rag_dev", "qwen2.5:7b", 60)["batch"]
    for seed in (1, 2):
        assert br.batch_generate(bid, {**REQ, "options": {"seed": seed}})["ok"]
    assert ("stop", "qwen2.5:7b") not in f.events
    assert br.batch_end(bid)["ok"]
    assert f.events == [
        ("lock", "roboforge:rag_dev", 60),
        ("chat", "qwen2.5:7b", B.BATCH_KEEP_ALIVE, 1),
        ("chat", "qwen2.5:7b", B.BATCH_KEEP_ALIVE, 2),
        ("stop", "qwen2.5:7b"),
        ("release", "roboforge:rag_dev"),
    ]
    assert B.BATCH_KEEP_ALIVE != 0
    assert br.batch_generate(bid, REQ)["error"] == "no_batch"


def test_batch_model_is_fixed_and_one_batch_at_a_time():
    f = Fake()
    br = bridge(f)
    bid = br.batch_start("roboforge:rag_dev", "qwen2.5:7b", 60)["batch"]
    assert br.batch_generate(bid, {**REQ, "model": "gemma3:4b"})["error"] == "wrong_model"
    assert br.batch_start("x", "qwen2.5:7b", 60)["error"] == "batch_active"
    br.batch_end(bid)


def test_idle_batch_is_ended():
    f, now = Fake(), [0.0]
    br = bridge(f, clock=lambda: now[0], batch_idle_s=1800)
    bid = br.batch_start("roboforge:rag_dev", "qwen2.5:7b", 60)["batch"]
    now[0] = 1799
    assert br.reap() == []
    now[0] = 1801
    assert br.reap() == [bid]
    assert f.events[-2:] == [("stop", "qwen2.5:7b"), ("release", "roboforge:rag_dev")]


def test_calls_are_logged(tmp_path):
    f = Fake()
    log = tmp_path / "bridge.jsonl"
    bridge(f, log_path=log).generate(REQ)
    rec = json.loads(log.read_text().splitlines()[-1])
    assert rec["mode"] == "interactive" and rec["model"] == "qwen2.5:7b" and rec["seed"] == 1
    assert rec["lock_owner"] == "roboforge:ask" and rec["ok"] and rec["load_s"] == 1.0


def test_http_roundtrip_with_client():
    f = Fake()
    srv = B.make_server(bridge(f), "127.0.0.1", 0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        c = BridgeClient(url)
        assert c.health()["ok"]
        assert c.generate("qwen2.5:7b", REQ["messages"], seed=1)["message"] == '{"found": false}'
        with c.batch("roboforge:rag_dev", "qwen2.5:7b") as b:
            assert b.generate(REQ["messages"], seed=2)["ok"]
        assert f.events[-1] == ("release", "roboforge:rag_dev")
        req = urllib.request.Request(url + "/nope", data=b"{}", method="POST")
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(req)
    finally:
        srv.shutdown()


def test_client_unreachable_bridge_is_a_clear_error():
    with pytest.raises(BridgeError, match="LLM bridge not reachable"):
        BridgeClient("http://127.0.0.1:9", timeout=1).health()


def test_bridge_is_stdlib_only():
    tree = ast.parse(Path(B.__file__).read_text())
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert mods - {"__future__"} <= set(sys.stdlib_module_names), mods - set(sys.stdlib_module_names)
