"""Keyword baseline (design 10): the same BM25, no LLM. Answer = the top 3 passages; refusal when the top BM25 score
is under a threshold tuned on the DEV set."""

from __future__ import annotations

from sqlalchemy.orm import Session

from .aliases import projects_named
from .retrieve import ChunkIndex, Source

NOT_FOUND = "not found in the sources"


def baseline_answer(session: Session, idx: ChunkIndex, question: str, threshold: float, k: int = 3) -> dict:
    hits = idx.bm25.search(question, k, idx.allowed(projects_named(question)))
    top = round(hits[0][1], 3) if hits else 0.0
    if top < threshold:
        return {"found": False, "answer": NOT_FOUND, "sources": [], "top_bm25": top}
    sources = [Source(**{**idx.rows[i].as_dict(), "score": round(s, 4)}) for i, s in hits]
    answer = "\n\n".join(f"[S{n}] {s.text}" for n, s in enumerate(sources, 1))
    return {"found": True, "answer": answer, "sources": [s.as_dict() for s in sources], "top_bm25": top}
