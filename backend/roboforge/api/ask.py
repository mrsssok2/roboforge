"""Ask RoboForge API (S5). POST /api/ask needs flags ask_rag + llm_bridge; /api/ask/baseline (no LLM) ask_rag only."""

from __future__ import annotations

import threading
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..embed.jobs import get_embedder
from ..llm.client import BridgeClient, BridgeError
from ..rag.answer import PROMPT_VERSION, Answerer, format_for
from ..rag.baseline import baseline_answer
from ..rag.config import RagConfig, load_rag_config
from ..rag.retrieve import ChunkIndex
from .deps import get_session, require_flag

router = APIRouter(prefix="/api/ask", tags=["ask"], dependencies=[Depends(require_flag("ask_rag"))])

DB = Annotated[Session, Depends(get_session)]
_index: ChunkIndex | None = None
_index_lock = threading.Lock()


def get_index(session: DB) -> ChunkIndex:
    global _index
    with _index_lock:
        if _index is None or _index.stale(session):
            _index = ChunkIndex.load(session)
        return _index


def get_query_embedder():
    return get_embedder()


def get_rag_config() -> RagConfig:
    return load_rag_config()


Cfg = Annotated[RagConfig, Depends(get_rag_config)]


def get_llm(cfg: Cfg):
    client = BridgeClient()

    def call(messages, seed):
        try:
            return client.generate(cfg.model, messages, seed=seed, temperature=cfg.temperature, fmt=format_for(cfg.k))
        except BridgeError as e:
            return {"ok": False, "error": "bridge_unreachable", "message": str(e)}

    return call


Index = Annotated[ChunkIndex, Depends(get_index)]
Embedder = Annotated[Any, Depends(get_query_embedder)]
LLM = Annotated[Any, Depends(get_llm)]


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.get("/config")
def config(c: Cfg) -> dict:
    return {
        "model": c.model,
        "seed": c.seed,
        "k": c.k,
        "prompt_version": PROMPT_VERSION,
        "gate": {"cosine_min": c.gate.cosine_min, "bm25_min": c.gate.bm25_min},
        "config_sha256": c.sha256,
    }


@router.post("", dependencies=[Depends(require_flag("llm_bridge"))])
def ask(body: AskIn, session: DB, idx: Index, embedder: Embedder, llm: LLM, c: Cfg):
    out = Answerer(llm, model=c.model, seed=c.seed, gate=c.gate, k=c.k, field_boost=c.field_boost).answer(
        session, idx, body.question, embedder
    )
    return JSONResponse(out, status_code=503 if out.get("reason") == "error" else 200)


@router.post("/baseline")
def baseline(body: AskIn, session: DB, idx: Index, c: Cfg) -> dict:
    return baseline_answer(session, idx, body.question, threshold=c.baseline_bm25_min, k=c.baseline_k)
