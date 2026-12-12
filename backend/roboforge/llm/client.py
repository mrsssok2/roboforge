"""Client of the host-side LLM bridge (used by the API's /ask and by the eval runner)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from contextlib import contextmanager

# Ollama defaults to a short context; 8 sources of ~1k chars + rules need ~4k tokens
NUM_CTX = 8192
DEFAULT_URL = os.environ.get("ROBOFORGE_LLM_BRIDGE_URL", "http://host.docker.internal:8765")


class BridgeError(Exception):
    pass


class BridgeClient:
    def __init__(self, url: str = DEFAULT_URL, timeout: float = 960):
        self.url, self.timeout = url.rstrip("/"), timeout

    def _req(self, path: str, body: dict | None = None) -> dict:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(
            self.url + path,
            data=data,
            method="GET" if body is None else "POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read())
        except urllib.error.URLError as exc:
            raise BridgeError(f"LLM bridge not reachable at {self.url}: {exc.reason}") from exc

    def health(self) -> dict:
        return self._req("/health")

    def generate(
        self, model: str, messages: list[dict], seed: int | None = None, temperature: float = 0.2, fmt=None
    ) -> dict:
        return self._req(
            "/generate",
            {
                "model": model,
                "messages": messages,
                "format": fmt,
                "options": {"seed": seed, "temperature": temperature, "num_ctx": NUM_CTX},
            },
        )

    @contextmanager
    def batch(self, owner: str, model: str, timeout: int = 60):
        start = self._req("/batch/start", {"owner": owner, "model": model, "timeout": timeout})
        if not start.get("ok"):
            raise BridgeError(start.get("message", "batch start failed"))
        bid = start["batch"]
        client = self

        class Batch:
            def generate(self, messages, seed=None, temperature=0.2, fmt=None):
                return client._req(
                    "/batch/generate",
                    {
                        "batch": bid,
                        "model": model,
                        "messages": messages,
                        "format": fmt,
                        "options": {"seed": seed, "temperature": temperature, "num_ctx": NUM_CTX},
                    },
                )

        try:
            yield Batch()
        finally:
            client._req("/batch/end", {"batch": bid})
