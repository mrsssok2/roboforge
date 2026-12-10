"""CLI: python -m roboforge.embed {project NAME | all | groups --threshold T | nn-stats}."""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_engine
from ..flags import is_on, load_flags
from ..models import Chunk, Project
from .jobs import build_groups, embed_project, get_embedder


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="roboforge.embed")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("project").add_argument("name")
    sub.add_parser("all")
    sub.add_parser("groups").add_argument("--threshold", type=float, required=True)
    sub.add_parser("nn-stats")
    a = ap.parse_args(argv)
    if not is_on("embeddings", load_flags()):
        print("refused: feature flag `embeddings` is off (ROBOFORGE_FLAGS=embeddings)", file=sys.stderr)
        return 2
    with Session(get_engine()) as s:
        if a.cmd in ("project", "all"):
            names = [a.name] if a.cmd == "project" else list(s.scalars(select(Project.name).order_by(Project.name)))
            for n in names:
                print(json.dumps(embed_project(s, n, get_embedder())))
                s.commit()
        elif a.cmd == "groups":
            print(json.dumps(build_groups(s, a.threshold)))
            s.commit()
        else:  # nearest-neighbour similarity distribution of the incident vectors (to report, not to tune)
            v = np.array(
                [e for e in s.scalars(select(Chunk.embedding).where(Chunk.kind == "incident"))], dtype=np.float32
            )
            sim = v @ v.T
            np.fill_diagonal(sim, -1)
            nn = sim.max(axis=1)
            print(
                json.dumps(
                    {
                        "incidents": len(v),
                        "nn_sim_percentiles": {p: round(float(np.percentile(nn, p)), 3) for p in (5, 25, 50, 75, 95)},
                        "all_pairs_median": round(float(np.median(sim[np.triu_indices(len(v), 1)])), 3),
                    }
                )
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
