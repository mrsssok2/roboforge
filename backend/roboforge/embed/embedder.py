"""Embedders. FastEmbedder = the real CPU model; HashEmbedder = deterministic stand-in for tests (no download)."""

from __future__ import annotations

import hashlib
import os
import re
from typing import Protocol

import numpy as np

from ..models import EMBED_DIM

MODEL_NAME = "BAAI/bge-small-en-v1.5"  # fastembed serves it as Qdrant/bge-small-en-v1.5-onnx-Q (quantized ONNX)


def batch_size() -> int:
    """Small batches: ONNX Runtime's attention buffers grow with batch x seq_len^2 and its arena keeps the peak.
    Batch 32 of ~512-token chunks pushed the worker past 1 GiB and into swap (RF-INC-0002)."""
    return int(os.environ.get("ROBOFORGE_EMBED_BATCH", "8"))


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> np.ndarray: ...  # (n, EMBED_DIM), L2-normalised


class FastEmbedder:
    """ONNX Runtime on CPU. threads kept low so other projects' jobs keep the CPU (CLAUDE.md: light load)."""

    def __init__(self, threads: int | None = None):
        import fastembed  # lazy: tests never import it

        self.name = f"{MODEL_NAME} (fastembed {fastembed.__version__})"
        self._model = fastembed.TextEmbedding(
            model_name=MODEL_NAME,
            cache_dir=os.environ.get("ROBOFORGE_MODEL_DIR", "/models"),
            threads=threads or int(os.environ.get("ROBOFORGE_EMBED_THREADS", "4")),
            providers=["CPUExecutionProvider"],
        )

    def embed(self, texts: list[str]) -> np.ndarray:
        vecs = np.array(list(self._model.embed(texts, batch_size=batch_size())), dtype=np.float32)
        return vecs / np.maximum(np.linalg.norm(vecs, axis=1, keepdims=True), 1e-12)


class HashEmbedder:
    """Bag of word hashes -> 384-d unit vector. Texts sharing words are similar; good enough for tests."""

    name = "hash-test-embedder"

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), EMBED_DIM), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"[a-z0-9]+", t.lower()):
                h = int(hashlib.md5(w.encode()).hexdigest(), 16)
                out[i, h % EMBED_DIM] += 1.0 if (h >> 9) & 1 else -1.0
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
