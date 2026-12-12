"""Host-side LLM bridge (design 8.1, S5). Runs on the WSL HOST with plain python3 (standard library only):

    python3 backend/roboforge/llm/bridge.py            # 127.0.0.1:8765; started with scripts/llm_bridge.sh

Why a bridge: Windows Ollama is reached from WSL only through `curl.exe` (WSL interop), which cannot run inside a
Linux container. The bridge also owns the shared GPU lock (`~/projects/.gpu_lock`) with real host pids.

- Interactive (`POST /generate`): lock with a 20 s timeout ("GPU busy (held by ...)" otherwise), `keep_alive: 0`,
  `ollama.exe stop <model>`, release. The GPU is free again right after every answer.
- Batch (`/batch/start` -> `/batch/generate` ... -> `/batch/end`): the lock is taken ONCE and the model stays loaded
  for the whole batch (`keep_alive` BATCH_KEEP_ALIVE); at the end `ollama.exe stop` + release. A batch idle for
  30 min is ended by a reaper thread, so a crashed runner never keeps the GPU.
- One LLM call at a time. Every call is logged as one JSON line (model, seed, mode, lock owner, durations).

Lock: a bash child sources scripts/gpu_lock.sh and runs `gpu_lock_acquire OWNER TIMEOUT`; it prints ACQUIRED and
then waits on stdin; closing its stdin makes it call gpu_lock_release (synchronous) and exit.
Nothing on Windows is changed (no OLLAMA_HOST, no .wslconfig)."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
LOCK_SCRIPT = REPO / "scripts/gpu_lock.sh"
CURL_EXE = os.environ.get("ROBOFORGE_CURL_EXE", "/mnt/c/Windows/System32/curl.exe")
OLLAMA_EXE = os.environ.get(
    "ROBOFORGE_OLLAMA_EXE", "/mnt/c/Users/" + os.environ.get("USER", "") + "/AppData/Local/Programs/Ollama/ollama.exe"
)
OLLAMA_URL = os.environ.get("ROBOFORGE_OLLAMA_URL", "http://127.0.0.1:11434")
INTERACTIVE_LOCK_TIMEOUT = 20
BATCH_KEEP_ALIVE = "60m"  # model stays loaded between batch calls; stopped explicitly at /batch/end
LOG_PATH = REPO / "var/llm_bridge.jsonl"


class GpuBusy(Exception):
    pass


def lock_status(script: Path = LOCK_SCRIPT) -> str:
    r = subprocess.run(["bash", str(script), "status"], capture_output=True, text=True, timeout=10)
    return (r.stdout or r.stderr).strip()


class LockSession:
    """Holds the shared GPU lock until release(). Raises GpuBusy (with the holder) after `timeout` seconds."""

    def __init__(self, owner: str, timeout: int, script: Path = LOCK_SCRIPT):
        self.owner = owner
        # the script path goes in through the environment: gpu_lock.sh compares $0 with its own path to decide
        # between "sourced" and "run as a command", so it must not be bash's $0 here
        self.p = subprocess.Popen(
            [
                "bash",
                "-c",
                'source "$RF_LOCK_SCRIPT" && gpu_lock_acquire "$1" "$2" && echo ACQUIRED'
                ' && read -r _; gpu_lock_release',
                "roboforge-bridge",
                owner,
                str(timeout),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env={**os.environ, "RF_LOCK_SCRIPT": str(script)},
        )
        line = self.p.stdout.readline().strip()
        if line != "ACQUIRED":
            self.p.wait(timeout=10)
            raise GpuBusy(lock_status(script))

    def release(self) -> None:
        if self.p.poll() is None:
            self.p.stdin.close()
            self.p.wait(timeout=15)


def ollama_chat(body: dict) -> dict:
    r = subprocess.run(
        [
            CURL_EXE,
            "-sS",
            "-m",
            "900",
            "-H",
            "Content-Type: application/json",
            "--data-binary",
            "@-",
            OLLAMA_URL + "/api/chat",
        ],
        input=json.dumps(body),
        capture_output=True,
        text=True,
        timeout=960,
        cwd="/mnt/c" if Path("/mnt/c").exists() else None,
    )
    if r.returncode != 0:
        raise RuntimeError(f"curl.exe exit {r.returncode}: {r.stderr.strip()[:300]}")
    out = json.loads(r.stdout)
    if "error" in out:
        raise RuntimeError(f"ollama: {out['error']}")
    return out


def ollama_stop(model: str) -> None:
    subprocess.run(
        [OLLAMA_EXE, "stop", model],
        capture_output=True,
        text=True,
        timeout=60,
        cwd="/mnt/c" if Path("/mnt/c").exists() else None,
    )


class Bridge:
    def __init__(
        self,
        lock_factory=LockSession,
        chat=ollama_chat,
        stop=ollama_stop,
        log_path: Path | None = None,
        clock=time.monotonic,
        batch_idle_s: float = 1800,
        interactive_timeout: int = INTERACTIVE_LOCK_TIMEOUT,
    ):
        self.lock_factory, self.chat, self.stop, self.log_path, self.clock = lock_factory, chat, stop, log_path, clock
        self.batch_idle_s, self.interactive_timeout = batch_idle_s, interactive_timeout
        self.mutex = threading.Lock()  # one LLM call (and one batch change) at a time
        self.batch: dict | None = None

    # -- helpers
    def _log(self, rec: dict) -> None:
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a") as f:
                f.write(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **rec}) + "\n")

    def _call(self, req: dict, keep_alive, mode: str, owner: str) -> dict:
        body = {
            "model": req["model"],
            "messages": req["messages"],
            "stream": False,
            "keep_alive": keep_alive,
            "options": req.get("options", {}),
        }
        if req.get("format") is not None:
            body["format"] = req["format"]
        t0 = time.monotonic()
        rec = {"mode": mode, "model": req["model"], "seed": body["options"].get("seed"), "lock_owner": owner}
        try:
            out = self.chat(body)
        except Exception as exc:  # reported to the caller, logged
            self._log({**rec, "ok": False, "error": str(exc)[:300], "wall_s": round(time.monotonic() - t0, 3)})
            return {"ok": False, "error": "llm_error", "message": str(exc)[:300]}
        timings = {
            "wall_s": round(time.monotonic() - t0, 3),
            "total_s": round(out.get("total_duration", 0) / 1e9, 3),
            "load_s": round(out.get("load_duration", 0) / 1e9, 3),
            "eval_count": out.get("eval_count"),
        }
        self._log({**rec, "ok": True, **timings})
        return {
            "ok": True,
            "message": out.get("message", {}).get("content", ""),
            "model": req["model"],
            "timings": timings,
            "lock_owner": owner,
        }

    # -- interactive
    def generate(self, req: dict, owner: str = "roboforge:ask") -> dict:
        with self.mutex:
            try:
                lock = self.lock_factory(owner, self.interactive_timeout)
            except GpuBusy as exc:
                return {"ok": False, "error": "gpu_busy", "message": f"GPU busy ({exc})"}
            try:
                return self._call(req, 0, "interactive", owner)
            finally:
                try:
                    self.stop(req["model"])
                finally:
                    lock.release()

    # -- batch
    def batch_start(self, owner: str, model: str, timeout: int = 60) -> dict:
        with self.mutex:
            if self.batch:
                return {"ok": False, "error": "batch_active", "message": f"batch {self.batch['owner']} is running"}
            try:
                lock = self.lock_factory(owner, timeout)
            except GpuBusy as exc:
                return {"ok": False, "error": "gpu_busy", "message": f"GPU busy ({exc})"}
            bid = uuid.uuid4().hex[:12]
            self.batch = {"id": bid, "owner": owner, "model": model, "lock": lock, "last": self.clock()}
            return {"ok": True, "batch": bid}

    def batch_generate(self, bid: str, req: dict) -> dict:
        with self.mutex:
            b = self.batch
            if not b or b["id"] != bid:
                return {"ok": False, "error": "no_batch", "message": "no such batch (ended or idle-reaped)"}
            if req["model"] != b["model"]:
                return {"ok": False, "error": "wrong_model", "message": f"batch model is {b['model']}"}
            b["last"] = self.clock()
            out = self._call(req, BATCH_KEEP_ALIVE, "batch", b["owner"])
            b["last"] = self.clock()
            return out

    def _end(self) -> None:
        b, self.batch = self.batch, None
        try:
            self.stop(b["model"])
        finally:
            b["lock"].release()

    def batch_end(self, bid: str) -> dict:
        with self.mutex:
            if not self.batch or self.batch["id"] != bid:
                return {"ok": False, "error": "no_batch", "message": "no such batch"}
            self._end()
            return {"ok": True}

    def reap(self) -> list[str]:
        with self.mutex:
            if self.batch and self.clock() - self.batch["last"] > self.batch_idle_s:
                bid = self.batch["id"]
                self._log({"mode": "batch", "event": "idle_reaped", "lock_owner": self.batch["owner"]})
                self._end()
                return [bid]
            return []

    def health(self) -> dict:
        b = self.batch
        return {"ok": True, "batch": None if not b else {"owner": b["owner"], "model": b["model"]}}


def make_server(bridge: Bridge, host: str, port: int) -> ThreadingHTTPServer:
    routes = {
        "/generate": lambda d: bridge.generate(d),
        "/batch/start": lambda d: bridge.batch_start(d["owner"], d["model"], int(d.get("timeout", 60))),
        "/batch/generate": lambda d: bridge.batch_generate(d["batch"], d),
        "/batch/end": lambda d: bridge.batch_end(d["batch"]),
    }

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, obj: dict) -> None:
            data = json.dumps(obj, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if self.path == "/health":
                self._send(200, bridge.health())
            else:
                self._send(404, {"ok": False, "error": "not_found"})

        def do_POST(self):  # noqa: N802
            fn = routes.get(self.path)
            if fn is None:
                return self._send(404, {"ok": False, "error": "not_found"})
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                self._send(200, fn(d))
            except (KeyError, ValueError) as exc:
                self._send(400, {"ok": False, "error": "bad_request", "message": str(exc)})

        def log_message(self, *a):  # quiet; calls are logged as JSON lines
            pass

    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    br = Bridge(log_path=LOG_PATH)
    host, port = (
        os.environ.get("ROBOFORGE_BRIDGE_HOST", "127.0.0.1"),
        int(os.environ.get("ROBOFORGE_BRIDGE_PORT", "8765")),
    )
    srv = make_server(br, host, port)

    def reaper():
        while True:
            time.sleep(60)
            br.reap()

    threading.Thread(target=reaper, daemon=True).start()
    print(f"llm bridge on {host}:{port} (pid {os.getpid()}), lock script {LOCK_SCRIPT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
