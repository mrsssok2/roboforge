"""Ask RoboForge eval runner (S5 dev / S7 held-out).

  python -m roboforge.rag.evalrun retrieval QUESTIONS            # CPU only: retrieval scores + gold rank (gate tuning)
  python -m roboforge.rag.evalrun dev QUESTIONS --out DIR        # 1 run: RAG (one GPU-lock batch) + BM25 baseline
  python -m roboforge.rag.evalrun heldout QUESTIONS --out DIR --pins PINS --frozen config/rag.frozen --seed N

held-out refuses unless ROBOFORGE_HELDOUT_STAGE=S7, the set's sha256 matches PINS and config/rag.yaml matches the
frozen hash (CLAUDE.md 3). The LLM runs as ONE bridge batch: lock once, model loaded for the batch, stop + release."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from sqlalchemy.orm import Session

from .answer import Answerer, Gate, format_for
from .baseline import baseline_answer
from .retrieve import ChunkIndex, retrieve
from .score import _gold_match, aggregate, score_one


class Refused(RuntimeError):
    pass


def load_questions(path: Path) -> list[dict]:
    qs, seen = [], set()
    for n, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        q = json.loads(line)
        for key in ("id", "question", "answerable", "must_include", "gold_sources"):
            if key not in q:
                raise ValueError(f"line {n}: missing {key}")
        if q["id"] in seen:
            raise ValueError(f"line {n}: duplicate id {q['id']}")
        if not q["answerable"] and (q["must_include"] or q["gold_sources"]):
            raise ValueError(f"line {n}: unanswerable question with must_include / gold_sources")
        seen.add(q["id"])
        qs.append(q)
    return qs


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_heldout(questions: Path, pins: Path, config: Path, frozen: Path) -> None:
    if os.environ.get("ROBOFORGE_HELDOUT_STAGE") != "S7":
        raise Refused("held-out runs only at S7 (set ROBOFORGE_HELDOUT_STAGE=S7 after the user's go)")
    pinned = {
        ln.split()[1].rsplit("/", 1)[-1]: ln.split()[0]
        for ln in Path(pins).read_text().splitlines()
        if len(ln.split()) == 2
    }
    if pinned.get(Path(questions).name) != _sha(questions):
        raise Refused(f"{Path(questions).name}: sha256 does not match PINS")
    if not Path(frozen).exists():
        raise Refused("config not frozen: write the sha256 of config/rag.yaml to config/rag.frozen first")
    if Path(frozen).read_text().split()[0] != _sha(config):
        raise Refused("config/rag.yaml changed after the freeze")


def retrieval_scores(session: Session, qs: list[dict], embedder, k: int = 8, field_boost: bool = False) -> list[dict]:
    idx = ChunkIndex.load(session)
    rows = []
    for q in qs:
        r = retrieve(session, idx, q["question"], embedder, k=k, field_boost=field_boost)
        rank = next(
            (n for n, s in enumerate(r.sources, 1) if any(_gold_match(s.as_dict(), g) for g in q["gold_sources"])), None
        )
        rows.append(
            {
                "id": q["id"],
                "answerable": q["answerable"],
                "top_bm25": r.top_bm25,
                "top_cosine": r.top_cosine,
                "gold_rank": rank,
                "projects": sorted(r.projects) if r.projects else None,
            }
        )
    return rows


def run(
    session: Session,
    qs: list[dict],
    embedder,
    *,
    llm,
    model: str,
    seed: int,
    gate: Gate,
    k: int,
    baseline_threshold: float,
    baseline_k: int,
    field_boost: bool = False,
) -> dict:
    idx = ChunkIndex.load(session)
    answerer = Answerer(llm, model=model, seed=seed, gate=gate, cache=False, k=k, field_boost=field_boost)
    out = {"rag": {"rows": []}, "baseline": {"rows": []}}
    for q in qs:
        o = answerer.answer(session, idx, q["question"], embedder)
        if o.get("reason") == "error":  # GPU busy / bridge down: the run is not valid, stop instead of scoring it
            raise RuntimeError(f"{q['id']}: {o.get('error')}: {o.get('message')}")
        out["rag"]["rows"].append({"id": q["id"], "score": score_one(q, o), "output": o})
        t0 = time.monotonic()
        b = baseline_answer(session, idx, q["question"], threshold=baseline_threshold, k=baseline_k)
        b = {**b, "cited": b["sources"], "latency_s": round(time.monotonic() - t0, 4)}
        out["baseline"]["rows"].append({"id": q["id"], "score": score_one(q, b), "output": b})
    for system in out.values():
        system["summary"] = aggregate([r["score"] for r in system["rows"]])
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m roboforge.rag.evalrun")
    ap.add_argument("mode", choices=["retrieval", "dev", "heldout"])
    ap.add_argument("questions", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--seeds", help="comma list, e.g. 1,2,3: all seeds in ONE GPU-lock batch")
    ap.add_argument("--pins", type=Path)
    ap.add_argument("--frozen", type=Path)
    a = ap.parse_args(argv)

    from ..db import get_engine
    from ..embed.jobs import get_embedder
    from ..llm.client import BridgeClient
    from ..settings import get_settings
    from .config import load_rag_config

    cfg = load_rag_config()
    cfg_path = get_settings().roboforge_config_dir / "rag.yaml"
    if a.mode == "heldout":
        if a.pins is None or a.frozen is None:
            raise Refused("held-out needs --pins and --frozen")
        check_heldout(a.questions, a.pins, cfg_path, a.frozen)
    elif "heldout" in str(a.questions.resolve()):
        raise Refused("a held-out file can only be run in held-out mode")
    qs = load_questions(a.questions)
    embedder = get_embedder()
    with Session(get_engine()) as session:
        if a.mode == "retrieval":
            for r in retrieval_scores(session, qs, embedder, k=cfg.k, field_boost=cfg.field_boost):
                print(json.dumps(r))
            return 0
        if a.seeds:
            seeds = [int(x) for x in a.seeds.split(",")]
        else:
            seeds = [a.seed if a.seed is not None else cfg.seed]
        base_meta = {
            "mode": a.mode,
            "questions": a.questions.name,
            "questions_sha256": _sha(a.questions),
            "config_sha256": cfg.sha256,
            "model": cfg.model,
            "k": cfg.k,
            "gate": vars(cfg.gate),
            "baseline_bm25_min": cfg.baseline_bm25_min,
            "field_boost": cfg.field_boost,
            "seeds_in_batch": seeds,
        }
        results = []
        t_batch = time.monotonic()
        client = BridgeClient()
        # ONE bridge batch for all seeds: the GPU lock is taken once, the model stays loaded, stop + release at the end
        with client.batch(owner=f"roboforge:eval-{a.mode}", model=cfg.model) as b:

            def llm(messages, s):
                return b.generate(messages, seed=s, temperature=cfg.temperature, fmt=format_for(cfg.k))

            for seed in seeds:
                meta = {**base_meta, "seed": seed, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
                t0 = time.monotonic()
                res = run(
                    session,
                    qs,
                    embedder,
                    llm=llm,
                    model=cfg.model,
                    seed=seed,
                    gate=cfg.gate,
                    k=cfg.k,
                    baseline_threshold=cfg.baseline_bm25_min,
                    baseline_k=cfg.baseline_k,
                    field_boost=cfg.field_boost,
                )
                meta["wall_s"] = round(time.monotonic() - t0, 1)
                results.append((seed, meta, res))
        batch_wall = round(time.monotonic() - t_batch, 1)
    a.out.mkdir(parents=True, exist_ok=True)
    for seed, meta, res in results:
        name = "run.json" if len(results) == 1 else f"run_seed{seed}.json"
        (a.out / name).write_text(json.dumps({"meta": {**meta, "batch_wall_s": batch_wall}, **res}, indent=1))
        print(
            json.dumps({"meta": meta, "rag": res["rag"]["summary"], "baseline": res["baseline"]["summary"]}, indent=1)
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
