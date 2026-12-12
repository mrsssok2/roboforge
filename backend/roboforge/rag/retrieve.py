"""Hybrid retrieval (design 7.4): own BM25 + bge-small cosine, fused with reciprocal rank fusion, top k.

RRF: score(chunk) = sum over the two ranked lists of 1 / (60 + rank). A chunk ranked well by BOTH lists beats one
ranked first by only one. Vector search is exact (numpy over the ~4k stored embeddings): an approximate index with a
project filter can return too few rows. humanoid2's byte-identical copies are stored once, under humanoid; they are
searched for a humanoid2 question and shown as `also_in`."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Chunk, Project, Run, SourceFile
from .aliases import projects_named
from .bm25 import BM25

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@dataclass
class Source:
    chunk_id: int
    project: str
    path: str
    line_start: int
    line_end: int
    heading: str | None
    text: str
    kind: str
    split: str | None
    commit: str
    also_in: list[str] = field(default_factory=list)
    score: float = 0.0

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


@dataclass
class Retrieval:
    sources: list[Source]
    projects: set[str] | None
    top_bm25: float
    top_cosine: float


def rrf(lists: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for ranked in lists:
        for rank, d in enumerate(ranked, 1):
            scores[d] = scores.get(d, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


def _signature(session: Session) -> tuple:
    return tuple(session.execute(select(func.count(Chunk.id), func.max(Chunk.id))).one())


class ChunkIndex:
    """All chunks in memory: BM25 index + embedding matrix + provenance. Reload when stale()."""

    def __init__(self, rows: list[Source], vectors: np.ndarray, signature: tuple):
        self.rows, self.vectors, self.signature = rows, vectors, signature
        self.bm25 = BM25([f"{r.path} {r.heading or ''} {r.text}" for r in rows])
        # field index (fix 3, S5): path + heading only; a third ranked list in the fusion when field_boost is on
        self.bm25_fields = BM25([f"{r.path} {r.heading or ''}" for r in rows])

    @classmethod
    def load(cls, session: Session) -> ChunkIndex:
        sig = _signature(session)
        split_of = dict(session.execute(select(Run.source_file_id, Run.split)).all())
        children: dict[int, list[str]] = {}
        for parent_id, child in session.execute(
            select(SourceFile.inherited_from_id, Project.name)
            .join(Project, Project.id == SourceFile.project_id)
            .where(SourceFile.inherited_from_id.is_not(None))
        ):
            children.setdefault(parent_id, []).append(child)
        q = (
            select(Chunk, Project.name, SourceFile.path, SourceFile.import_commit)
            .join(Project, Project.id == Chunk.project_id)
            .join(SourceFile, SourceFile.id == Chunk.source_file_id)
            .where(Chunk.embedding.is_not(None))
            .order_by(Chunk.id)
        )
        rows, vecs = [], []
        for c, pname, path, commit in session.execute(q):
            rows.append(
                Source(
                    c.id,
                    pname,
                    path,
                    c.line_start,
                    c.line_end,
                    c.heading,
                    c.text,
                    c.kind,
                    split_of.get(c.source_file_id),
                    commit,
                    sorted(children.get(c.source_file_id, [])),
                )
            )
            vecs.append(np.asarray(c.embedding, dtype=np.float32))
        mat = np.vstack(vecs) if vecs else np.zeros((0, 384), dtype=np.float32)
        return cls(rows, mat, sig)

    def stale(self, session: Session) -> bool:
        return _signature(session) != self.signature

    def allowed(self, projects: set[str] | None) -> set[int] | None:
        if not projects:
            return None
        return {i for i, r in enumerate(self.rows) if r.project in projects or projects & set(r.also_in)}


def embed_query(embedder, question: str) -> np.ndarray:
    prefix = BGE_QUERY_PREFIX if "bge" in getattr(embedder, "name", "").lower() else ""
    return embedder.embed([prefix + question])[0]


def retrieve(
    session: Session,
    idx: ChunkIndex,
    question: str,
    embedder,
    k: int = 8,
    n_candidates: int = 50,
    field_boost: bool = False,
) -> Retrieval:
    projects = projects_named(question)
    allowed = idx.allowed(projects)
    bm = idx.bm25.search(question, n_candidates, allowed)
    sims = idx.vectors @ embed_query(embedder, question) if len(idx.rows) else np.zeros(0)
    cand = np.arange(len(idx.rows)) if allowed is None else np.array(sorted(allowed), dtype=int)
    vec_rank = cand[np.argsort(-sims[cand], kind="stable")][:n_candidates] if len(cand) else []
    lists = [[i for i, _ in bm], [int(i) for i in vec_rank]]
    if field_boost:
        lists.append([i for i, _ in idx.bm25_fields.search(question, n_candidates, allowed)])
    fused = rrf(lists)[:k]
    sources = []
    for i, score in fused:
        r = idx.rows[i]
        sources.append(Source(**{**r.as_dict(), "score": round(score, 6)}))
    top_cos = float(sims[cand].max()) if len(cand) else 0.0
    return Retrieval(sources, projects, round(bm[0][1], 4) if bm else 0.0, round(top_cos, 4))
