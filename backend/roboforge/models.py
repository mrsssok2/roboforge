"""ORM models (design section 4 / 14 S1). Postgres only (JSONB, ARRAY)."""

from __future__ import annotations

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

EMBED_DIM = 384  # BAAI/bge-small-en-v1.5


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "project"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    repo_path: Mapped[str] = mapped_column(Text)
    branch: Mapped[str] = mapped_column(String(128))
    fork_of: Mapped[str | None] = mapped_column(String(64))
    import_commit: Mapped[str] = mapped_column(String(40))
    commit_time: Mapped[str | None] = mapped_column(String(40))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    counts: Mapped[dict] = mapped_column(JSONB, default=dict)  # per path class, parsers, errors, timings


class SourceFile(Base):
    __tablename__ = "source_file"
    __table_args__ = (UniqueConstraint("project_id", "path"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(Text)
    blob_sha: Mapped[str] = mapped_column(String(40))
    size: Mapped[int] = mapped_column(BigInteger)
    path_class: Mapped[str] = mapped_column(String(16))  # parse | list_only | heldout_data
    status: Mapped[str] = mapped_column(String(16))  # parsed | stored | listed | heldout_data | error
    parser: Mapped[str | None] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(Text)
    import_commit: Mapped[str] = mapped_column(String(40))
    last_commit: Mapped[str | None] = mapped_column(String(40))
    last_commit_date: Mapped[str | None] = mapped_column(String(40))
    n_lines: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str | None] = mapped_column(Text)  # committed content (PARSE class only)
    inherited_from_id: Mapped[int | None] = mapped_column(ForeignKey("source_file.id", ondelete="SET NULL"))


class Run(Base):
    __tablename__ = "run"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_file.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # md | json
    name: Mapped[str] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    date: Mapped[date | None] = mapped_column(Date)
    date_source: Mapped[str | None] = mapped_column(String(16))  # filename | commit
    split: Mapped[str] = mapped_column(String(16), index=True)  # dev | heldout | practice | mixed | unknown
    # where the split came from: filename | title | heading | preamble | link | inherited | none
    split_source: Mapped[str] = mapped_column(String(16), default="none", server_default="none")
    split_reason: Mapped[str | None] = mapped_column(Text)  # shown on the run page (WHY this split / WHY unknown)
    verdict: Mapped[str | None] = mapped_column(Text)
    verdict_line: Mapped[int | None] = mapped_column(Integer)
    n_results: Mapped[int] = mapped_column(Integer, default=0)
    truncated: Mapped[int] = mapped_column(Integer, default=0)
    results: Mapped[list[Result]] = relationship(
        back_populates="run", cascade="all, delete-orphan", passive_deletes=True
    )


class Result(Base):
    __tablename__ = "result"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("run.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_file.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # table | check | verdict | json
    name: Mapped[str] = mapped_column(Text)
    value: Mapped[float] = mapped_column(Float)
    value_text: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str | None] = mapped_column(String(32))
    threshold: Mapped[float | None] = mapped_column(Float)
    threshold_text: Mapped[str | None] = mapped_column(String(64))
    ok: Mapped[bool | None] = mapped_column(Boolean)
    comparator: Mapped[str | None] = mapped_column(String(2))
    split: Mapped[str] = mapped_column(String(16), index=True)
    context: Mapped[str | None] = mapped_column(Text)
    line: Mapped[int] = mapped_column(Integer)
    quote: Mapped[str] = mapped_column(Text)  # <= 240-char window when the line is long (RF-INC-0001)
    quote_col: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    run: Mapped[Run] = relationship(back_populates="results")


class Threshold(Base):
    __tablename__ = "threshold"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_file.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(Text)
    value: Mapped[float] = mapped_column(Float)
    value_text: Mapped[str] = mapped_column(String(64))
    line: Mapped[int] = mapped_column(Integer)
    quote: Mapped[str] = mapped_column(Text)
    quote_col: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Incident(Base):
    __tablename__ = "incident"
    __table_args__ = (UniqueConstraint("project_id", "line"), Index("ix_incident_ext", "project_id", "ext_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_file.id", ondelete="CASCADE"))
    ext_id: Mapped[str] = mapped_column(String(64))
    line: Mapped[int] = mapped_column(Integer)
    date: Mapped[date | None] = mapped_column(Date, index=True)
    date_raw: Mapped[str] = mapped_column(String(64))
    robot: Mapped[str | None] = mapped_column(Text)
    env: Mapped[str | None] = mapped_column(Text)
    symptom: Mapped[str] = mapped_column(Text)
    root_cause: Mapped[str] = mapped_column(Text)
    root_cause_status: Mapped[str] = mapped_column(String(16), index=True)
    evidence: Mapped[list] = mapped_column(JSONB)
    fix_commits: Mapped[list[str]] = mapped_column(ARRAY(Text))
    test_added: Mapped[str | None] = mapped_column(Text)
    logs: Mapped[list] = mapped_column(JSONB)
    extra_keys: Mapped[list[str]] = mapped_column(ARRAY(Text))
    raw: Mapped[dict] = mapped_column(JSONB)
    raw_line: Mapped[str] = mapped_column(Text)
    inherited_from_id: Mapped[int | None] = mapped_column(ForeignKey("incident.id", ondelete="SET NULL"))


class ImportJob(Base):
    __tablename__ = "import_job"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), default="import", server_default="import")  # import | embed
    project: Mapped[str | None] = mapped_column(String(64))  # None = all projects
    force: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    # queued | running | done | failed | refused
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    worker: Mapped[str | None] = mapped_column(String(64))
    counts: Mapped[dict] = mapped_column(JSONB, default=dict)
    errors: Mapped[list] = mapped_column(JSONB, default=list)
    trigger: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")  # manual | auto
    progress: Mapped[dict | None] = mapped_column(JSONB)  # written while running (separate connection)


class Chunk(Base):
    """A retrievable piece of a committed file (S3): line range, full-text column, CPU embedding."""

    __tablename__ = "chunk"
    __table_args__ = (
        Index("ix_chunk_tsv", "tsv", postgresql_using="gin"),
        Index(
            "ix_chunk_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_file.id", ondelete="CASCADE"), index=True)
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incident.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # md | incident | json | yaml
    line_start: Mapped[int] = mapped_column(Integer)
    line_end: Mapped[int] = mapped_column(Integer)
    heading: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    tsv = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', coalesce(heading, '') || ' ' || text)", persisted=True)
    )
    embedding = mapped_column(Vector(EMBED_DIM), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128))


class IncidentGroup(Base):
    """Similar-incident group from clustering the incident vectors (no LLM). label stays NULL until S6."""

    __tablename__ = "incident_group"
    id: Mapped[int] = mapped_column(primary_key=True)
    method: Mapped[str] = mapped_column(String(64))
    threshold: Mapped[float] = mapped_column(Float)
    model: Mapped[str] = mapped_column(String(128))
    size: Mapped[int] = mapped_column(Integer)
    projects: Mapped[list[str]] = mapped_column(ARRAY(Text))
    mean_similarity: Mapped[float] = mapped_column(Float)
    label: Mapped[str | None] = mapped_column(Text)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IncidentGroupMember(Base):
    __tablename__ = "incident_group_member"
    group_id: Mapped[int] = mapped_column(ForeignKey("incident_group.id", ondelete="CASCADE"), primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incident.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    score: Mapped[float] = mapped_column(Float)  # mean cosine similarity to the other members


WHATIF_LABEL = "WHAT-IF, not a result"


class WhatifRun(Base):
    """A stored What-if (design 9.4). Lives only in RoboForge's DB; the label is enforced by a CHECK constraint."""

    __tablename__ = "whatif_run"
    __table_args__ = (CheckConstraint(f"label = '{WHATIF_LABEL}'", name="ck_whatif_run_label"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    adapter: Mapped[str] = mapped_column(String(16))  # A1 | A3
    # run ids change on re-import (delete + reinsert): keep the What-if, keep a snapshot of what it was run on
    run_id: Mapped[int | None] = mapped_column(ForeignKey("run.id", ondelete="SET NULL"), index=True)
    project: Mapped[str] = mapped_column(String(64))
    path: Mapped[str] = mapped_column(Text)
    commit: Mapped[str] = mapped_column(String(40))
    family: Mapped[str | None] = mapped_column(String(64))
    changed_thresholds: Mapped[dict] = mapped_column(JSONB)
    parity_ok: Mapped[bool] = mapped_column(Boolean)
    output: Mapped[dict] = mapped_column(JSONB)
    label: Mapped[str] = mapped_column(Text, default=WHATIF_LABEL, server_default=WHATIF_LABEL)


class LlmOutput(Base):
    """Cache + audit of one Ask RoboForge LLM call (S5). key = sha256(model, seed, prompt version, messages)."""

    __tablename__ = "llm_output"
    id: Mapped[int] = mapped_column(primary_key=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    key: Mapped[str] = mapped_column(String(64), unique=True)
    model: Mapped[str] = mapped_column(String(64))
    seed: Mapped[int] = mapped_column(Integer)
    prompt_version: Mapped[str] = mapped_column(String(32))
    question: Mapped[str] = mapped_column(Text)
    output: Mapped[str] = mapped_column(Text)  # raw model message
    timings: Mapped[dict] = mapped_column(JSONB, default=dict)
