"""config/rag.yaml -> RagConfig (model, seed, k, gate, baseline threshold)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import yaml

from ..settings import get_settings
from .answer import Gate


@dataclass(frozen=True)
class RagConfig:
    model: str
    seed: int
    temperature: float
    k: int
    gate: Gate
    baseline_k: int
    baseline_bm25_min: float
    field_boost: bool
    sha256: str


def load_rag_config() -> RagConfig:
    path = get_settings().roboforge_config_dir / "rag.yaml"
    raw = path.read_bytes()
    c = yaml.safe_load(raw)
    return RagConfig(
        model=c["model"],
        seed=int(c["seed"]),
        temperature=float(c["temperature"]),
        k=int(c["k"]),
        gate=Gate(float(c["gate"]["cosine_min"]), float(c["gate"]["bm25_min"])),
        baseline_k=int(c["baseline"]["k"]),
        baseline_bm25_min=float(c["baseline"]["bm25_min"]),
        field_boost=bool(c.get("retrieval", {}).get("field_boost", False)),
        sha256=hashlib.sha256(raw).hexdigest(),
    )
