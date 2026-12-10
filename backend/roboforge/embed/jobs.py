"""Embed one project's committed text into `chunk` rows; build similar-incident groups (design 14 S3)."""

from __future__ import annotations

import os
import time
from functools import lru_cache

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import Chunk, Incident, IncidentGroup, IncidentGroupMember, Project, SourceFile
from .chunking import chunk_json_summary, chunk_markdown, chunk_plain, incident_text
from .embedder import Embedder, FastEmbedder, HashEmbedder
from .grouping import average_linkage_groups, member_scores

BATCH = 64
GROUP_METHOD = "average-linkage cosine"


@lru_cache
def get_embedder() -> Embedder:
    return HashEmbedder() if os.environ.get("ROBOFORGE_EMBEDDER") == "hash" else FastEmbedder()


def _embed_input(project: str, path: str, heading: str | None, text: str) -> str:
    return f"{project} | {path}" + (f" | {heading}" if heading else "") + "\n" + text


def embed_project(session: Session, name: str, embedder: Embedder) -> dict:
    t0 = time.monotonic()
    project = session.scalar(select(Project).where(Project.name == name))
    if project is None:
        raise ValueError(f"project {name!r} not imported")
    session.execute(delete(Chunk).where(Chunk.project_id == project.id))
    rows: list[Chunk] = []
    inputs: list[str] = []
    files = session.scalars(
        select(SourceFile).where(
            SourceFile.project_id == project.id, SourceFile.text.is_not(None), SourceFile.inherited_from_id.is_(None)
        )
    )
    for sf in files:
        if sf.path.endswith(".md"):
            kind, pieces = "md", chunk_markdown(sf.text)
        elif sf.parser == "summary_json":
            kind, pieces = "json", chunk_json_summary(sf.text, sf.path)
        elif sf.parser == "thresholds_yaml":
            kind, pieces = "yaml", chunk_plain(sf.text, heading=sf.path)
        else:
            continue  # incidents.jsonl: one chunk per record below; other data files not chunked in S3
        for c in pieces:
            rows.append(
                Chunk(
                    project_id=project.id,
                    source_file_id=sf.id,
                    kind=kind,
                    line_start=c.line_start,
                    line_end=c.line_end,
                    heading=c.heading,
                    text=c.text,
                )
            )
            inputs.append(_embed_input(name, sf.path, c.heading, c.text))
    for inc in session.scalars(
        select(Incident).where(Incident.project_id == project.id, Incident.inherited_from_id.is_(None))
    ):
        text = incident_text(
            name,
            inc.ext_id,
            inc.date_raw,
            inc.robot,
            inc.env,
            inc.symptom,
            inc.root_cause,
            inc.root_cause_status,
            inc.fix_commits,
        )
        rows.append(
            Chunk(
                project_id=project.id,
                source_file_id=inc.source_file_id,
                incident_id=inc.id,
                kind="incident",
                line_start=inc.line,
                line_end=inc.line,
                heading=inc.ext_id,
                text=text,
            )
        )
        inputs.append(text)
    t_chunk = time.monotonic()
    for i in range(0, len(rows), BATCH):
        vecs = embedder.embed(inputs[i : i + BATCH])
        for row, v in zip(rows[i : i + BATCH], vecs, strict=True):
            row.embedding = v
            row.model = embedder.name
    session.add_all(rows)
    session.flush()
    kinds: dict[str, int] = {}
    for r in rows:
        kinds[r.kind] = kinds.get(r.kind, 0) + 1
    return {
        "project": name,
        "chunks": len(rows),
        "by_kind": kinds,
        "model": embedder.name,
        "long_inputs_over_2000_chars": sum(len(x) > 2000 for x in inputs),
        "seconds_chunk": round(t_chunk - t0, 2),
        "seconds_embed": round(time.monotonic() - t_chunk, 2),
    }


def build_groups(session: Session, threshold: float) -> dict:
    """Cluster all own (not inherited) incident vectors across projects; replaces the previous groups."""
    rows = session.execute(
        select(Chunk.incident_id, Chunk.embedding, Chunk.model, Project.name)
        .join(Project, Project.id == Chunk.project_id)
        .where(Chunk.kind == "incident")
        .order_by(Chunk.incident_id)
    ).all()
    session.execute(delete(IncidentGroup))
    if len(rows) < 2:
        return {"incidents": len(rows), "groups": 0}
    vecs = np.array([r.embedding for r in rows], dtype=np.float32)
    groups = average_linkage_groups(vecs, threshold)
    for members in groups:
        scores = member_scores(vecs, members)
        g = IncidentGroup(
            method=GROUP_METHOD,
            threshold=threshold,
            model=rows[0].model,
            size=len(members),
            projects=sorted({rows[m].name for m in members}),
            mean_similarity=float(np.mean(scores)),
        )
        session.add(g)
        session.flush()
        session.add_all(
            IncidentGroupMember(group_id=g.id, incident_id=rows[m].incident_id, score=s)
            for m, s in zip(members, scores, strict=True)
        )
    session.flush()
    sizes = [len(m) for m in groups]
    return {
        "incidents": len(rows),
        "groups": len(groups),
        "grouped_incidents": sum(sizes),
        "sizes": sorted(sizes, reverse=True),
        "cross_project_groups": sum(len({rows[m].name for m in g}) > 1 for g in groups),
        "threshold": threshold,
    }
