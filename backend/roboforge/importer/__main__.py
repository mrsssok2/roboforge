"""CLI: python -m roboforge.importer {worker | enqueue | run | provenance | report}."""

from __future__ import annotations

import argparse
import json
import logging
import sys

from sqlalchemy.orm import Session

from ..db import get_engine
from ..flags import is_on, load_flags
from ..models import ImportJob
from .config import load_import_config


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="roboforge.importer")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("worker")
    for name in ("enqueue", "run"):
        p = sub.add_parser(name)
        p.add_argument("--project")
        p.add_argument("--force", action="store_true")
    p = sub.add_parser("provenance")
    p.add_argument("--out")
    p = sub.add_parser("report")
    p.add_argument("--provenance", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--extra", help="markdown file appended as-is (measured memory, timings)")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    if a.cmd == "worker":
        from .worker import run_forever

        run_forever()
        return 0
    if a.cmd == "enqueue":
        with Session(get_engine()) as s:
            job = ImportJob(project=a.project, force=a.force)
            s.add(job)
            s.commit()
            print(job.id)
        return 0
    if a.cmd == "run":
        from .worker import process

        if not is_on("importer", load_flags()):
            print("refused: feature flag `importer` is off (ROBOFORGE_FLAGS=importer)", file=sys.stderr)
            return 2
        with Session(get_engine()) as s:
            job = ImportJob(project=a.project, force=a.force, status="running", worker="cli")
            s.add(job)
            s.commit()
            process(s, job)
            job = s.get(ImportJob, job.id)
            print(
                json.dumps(
                    {"job": job.id, "status": job.status, "counts": job.counts, "errors": job.errors},
                    default=str,
                    indent=1,
                )
            )
            return 0 if job.status == "done" else 1
    if a.cmd == "provenance":
        from .provenance import check

        with Session(get_engine()) as s:
            res = check(s, load_import_config())
        out = json.dumps(res, indent=1, default=str)
        if a.out:
            open(a.out, "w").write(out)
        print(json.dumps(res["_total"]))
        return 0 if res["_total"]["checked"] and res["_total"]["ok"] == res["_total"]["checked"] else 1
    if a.cmd == "report":
        from .report import write_report

        with Session(get_engine()) as s:
            write_report(s, json.load(open(a.provenance)), a.out, a.extra)
        print(a.out)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
