"""Ask RoboForge answer flow (design 7.4 / S5 plan): retrieve -> weak-retrieval gate -> LLM (JSON) -> guard ->
one retry with the violations -> otherwise "not found in the sources". The LLM only sees the retrieved sources."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import LlmOutput
from .aliases import name_patterns
from .guard import CITE, LABELS, check, question_patterns, sentences
from .retrieve import ChunkIndex, Source, retrieve

NOT_FOUND = "not found in the sources"
PROMPT_VERSION = "ask-v3"
# v2 (RF-INC-0006): the answer is a list of sentences, each with its own source ids, enforced by the JSON schema.
# v3 (S5 DEV run 1, v1 questions D003 / D004 / D018): answer what the sources support, give every differing value
# with its source, refuse a question whose premise the sources do not show.
SYSTEM = """You answer questions about five robot projects (gurdy2, gurdy3, gurdy4, humanoid, humanoid2) using ONLY \
the numbered sources given. Rules:
1. Answer in 1-4 short sentences. Give every sentence the ids of the sources it comes from ("sources": ["S2"]).
2. Copy every number, ID, date and name with digits exactly as the cited source writes it, and cite the source \
that contains it. Never compute, convert, estimate or round to a new value.
3. If the sources answer the question or part of it, answer that part (found=true); do not refuse because the \
answer is short or partial.
4. If sources give different values for the same thing (for example an older and a newer run), give each value \
with its own source and what it was measured on.
5. If the question assumes something the sources do not show (a test, run, world, part or event that is not in \
them), reply {"found": false, "sentences": []}. Facts about something similar do not answer it.
6. Say whether a cited result is held-out, dev, test split or practice when the source line gives that split.
Do not use outside knowledge.
Reply with JSON only: {"found": true, "sentences": [{"text": "...", "sources": ["S1"]}]}"""


def format_for(k: int) -> dict:
    """JSON schema for the reply; source ids limited to the k sources given."""
    return {
        "type": "object",
        "properties": {
            "found": {"type": "boolean"},
            "sentences": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "sources": {
                            "type": "array",
                            "items": {"type": "string", "enum": [f"S{i}" for i in range(1, k + 1)]},
                        },
                    },
                    "required": ["text", "sources"],
                },
            },
        },
        "required": ["found", "sentences"],
    }


FORMAT = format_for(8)


def assemble(reply: dict) -> str:
    """{"sentences": [{"text", "sources"}]} -> "text [S1][S2]. text [S3]." (v1 replies: the "answer" string)."""
    if "sentences" not in reply:
        return str(reply.get("answer", "")).strip()
    out = []
    for item in reply.get("sentences") or []:
        cites = "".join(f"[{c}]" for c in dict.fromkeys(item.get("sources") or []))
        # one item may hold several sentences: every sentence gets the item's ids (RF-INC-0009)
        # labels written in the text are dropped, never turned into citations (RF-INC-0015; no re-attribution)
        for sent in sentences(CITE.sub("", LABELS.sub("", str(item.get("text", "")))).strip()):
            end = sent[-1] if sent[-1] in ".!?" else "."
            body = sent[:-1].rstrip() if sent[-1] in ".!?" else sent
            if body:
                out.append(f"{body} {cites}{end}" if cites else f"{body}{end}")
    return " ".join(out)


@dataclass(frozen=True)
class Gate:
    """Weak retrieval = BOTH the best cosine and the best BM25 score are under their thresholds (tuned on DEV)."""

    cosine_min: float
    bm25_min: float

    def weak(self, top_cosine: float, top_bm25: float) -> bool:
        return top_cosine < self.cosine_min and top_bm25 < self.bm25_min


def source_block(n: int, s: Source) -> str:
    split = f"split {s.split}" if s.split else "split not recorded"
    also = f", same file also in {', '.join(s.also_in)}" if s.also_in else ""
    head = f" | {s.heading}" if s.heading else ""
    where = f"{s.project} {s.path}:{s.line_start}-{s.line_end}"
    return f"[S{n}] {where} ({split}, commit {s.commit[:7]}{also}){head}\n{s.text}"


def user_prompt(question: str, sources: list[Source]) -> str:
    blocks = "\n\n".join(source_block(n, s) for n, s in enumerate(sources, 1))
    return f"Sources:\n\n{blocks}\n\nQuestion: {question}"


class Answerer:
    def __init__(
        self,
        llm: Callable[[list[dict], int], dict],
        model: str,
        seed: int,
        gate: Gate,
        cache: bool = True,
        k: int = 8,
        field_boost: bool = False,
    ):
        self.llm, self.model, self.seed, self.gate, self.cache, self.k = llm, model, seed, gate, cache, k
        self.field_boost = field_boost

    def _key(self, messages: list[dict]) -> str:
        raw = json.dumps([self.model, self.seed, PROMPT_VERSION, messages], sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _call(self, session: Session, question: str, messages: list[dict]) -> tuple[dict, bool]:
        key = self._key(messages)
        if self.cache:
            hit = session.scalar(select(LlmOutput).where(LlmOutput.key == key))
            if hit is not None:
                return {"ok": True, "message": hit.output, "timings": hit.timings}, True
        r = self.llm(messages, self.seed)
        if r.get("ok") and self.cache:
            session.add(
                LlmOutput(
                    key=key,
                    model=self.model,
                    seed=self.seed,
                    prompt_version=PROMPT_VERSION,
                    question=question,
                    output=r["message"],
                    timings=r.get("timings") or {},
                )
            )
            session.commit()
        return r, False

    def answer(self, session: Session, idx: ChunkIndex, question: str, embedder) -> dict:
        t0 = time.monotonic()
        ret = retrieve(session, idx, question, embedder, k=self.k, field_boost=self.field_boost)
        sources = ret.sources
        base = {
            "question": question,
            "model": self.model,
            "prompt_version": PROMPT_VERSION,
            "sources": [{"id": f"S{n}", **s.as_dict()} for n, s in enumerate(sources, 1)],
            "retrieval": {
                "top_bm25": ret.top_bm25,
                "top_cosine": ret.top_cosine,
                "projects": sorted(ret.projects) if ret.projects else None,
            },
            "cited": [],
            "guard": None,
            "cached": False,
            "llm_s": 0.0,
        }

        def done(**kw):
            return {**base, **kw, "latency_s": round(time.monotonic() - t0, 3)}

        if not sources or self.gate.weak(ret.top_cosine, ret.top_bm25):
            return done(found=False, answer=NOT_FOUND, reason="weak_retrieval")
        by_id = {n: s.text for n, s in enumerate(sources, 1)}
        ignore = name_patterns() + question_patterns(question)
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_prompt(question, sources)}]
        violations: list[str] = []
        cached_all = True
        llm_s = 0.0
        for attempt in (0, 1):
            r, cached = self._call(session, question, messages)
            cached_all = cached_all and cached
            if not r.get("ok"):
                return {
                    "found": False,
                    "error": r.get("error", "llm_error"),
                    "message": r.get("message", ""),
                    "answer": None,
                    "reason": "error",
                }
            llm_s += float((r.get("timings") or {}).get("wall_s") or 0)
            raw = r["message"]
            try:
                reply = json.loads(raw)
                if not isinstance(reply, dict):
                    raise ValueError("not an object")
            except ValueError:
                reply, violations = None, ["the reply is not valid JSON {found, sentences}"]
            if reply is not None:
                if not reply.get("found"):
                    return done(
                        found=False,
                        answer=NOT_FOUND,
                        reason="llm",
                        cached=cached_all,
                        llm_s=round(llm_s, 3),
                        guard={"ok": True, "retried": attempt == 1, "violations": []},
                    )
                text = assemble(reply)
                violations = check(text, by_id, ignore=ignore) if text else ["empty answer"]
                if not violations:
                    used = sorted({int(c) for c in CITE.findall(text)})
                    cited = [{"id": f"S{n}", **sources[n - 1].as_dict()} for n in used]
                    return done(
                        found=True,
                        answer=text,
                        reason=None,
                        cited=cited,
                        cached=cached_all,
                        llm_s=round(llm_s, 3),
                        guard={"ok": True, "retried": attempt == 1, "violations": []},
                    )
            if attempt == 0:
                fix = "\n".join(f"- {v}" for v in violations)
                messages = messages + [
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": f"Your answer broke the rules:\n{fix}\nAnswer again following every "
                        "rule. Use only numbers written in the sources you cite; if you cannot, reply found=false.",
                    },
                ]
        return done(
            found=False,
            answer=NOT_FOUND,
            reason="guard",
            cached=cached_all,
            llm_s=round(llm_s, 3),
            guard={"ok": False, "retried": True, "violations": violations},
        )
