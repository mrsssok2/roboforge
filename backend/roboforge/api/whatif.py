"""S4 What-if Lab API (flag `whatif_lab`). Every response carries label 'WHAT-IF, not a result' (design 9.4)."""

from __future__ import annotations

import csv
import io
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..models import WHATIF_LABEL, WhatifRun
from ..whatif import api_support
from ..whatif.core import LABEL
from .deps import get_session, require_flag

router = APIRouter(prefix="/api/whatif", tags=["whatif"], dependencies=[Depends(require_flag("whatif_lab"))])
DB = Annotated[Session, Depends(get_session)]
Adapter = Literal["A1", "A3"]
assert LABEL == WHATIF_LABEL


class WhatifRequest(BaseModel):
    adapter: Adapter
    run_id: int
    thresholds: dict = {}


def _target(s: Session, adapter: str, run_id: int):
    try:
        return api_support.target(s, adapter, run_id)
    except api_support.NotForAdapter as e:
        raise HTTPException(404, str(e)) from e


def _rescore(s: Session, adapter: str, t, overrides: dict) -> dict:
    try:
        return api_support.rescore(s, adapter, t, overrides)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/adapters")
def adapters() -> dict:
    return {"label": LABEL, "adapters": api_support.adapters()}


@router.get("/runs")
def runs(s: DB, adapter: Adapter) -> dict:
    out = []
    for t in api_support.candidates(s, adapter):
        r = api_support.rescore(s, adapter, t, {})
        out.append(
            {
                "run_id": t.run.id,
                "project": t.project.name,
                "path": t.sf.path,
                "title": t.run.title,
                "split": t.run.split,
                "family": t.family,
                "verdict": r["verdict"]["original"],
                "parity_ok": r["parity"]["ok"],
                "parity_failures": r["parity"]["failures"],
                "items": len(r["items"]),
                "rescorable": sum(i["status"] == "rescored" for i in r["items"]),
            }
        )
    return {"label": LABEL, "adapter": adapter, "runs": out}


@router.get("/runs/{adapter}/{run_id}")
def run_detail(adapter: Adapter, run_id: int, s: DB) -> dict:
    return _rescore(s, adapter, _target(s, adapter, run_id), {})


@router.post("", status_code=201)
def create(req: WhatifRequest, s: DB) -> dict:
    t = _target(s, req.adapter, req.run_id)
    out = _rescore(s, req.adapter, t, req.thresholds)
    if not out["parity"]["ok"]:
        f = out["parity"]["failures"][0]
        raise HTTPException(409, f"cannot re-score: parity failed at {f['item']} ({f['reason']})")
    w = WhatifRun(
        adapter=req.adapter,
        run_id=t.run.id,
        project=t.project.name,
        path=t.sf.path,
        commit=t.sf.import_commit,
        family=t.family,
        changed_thresholds=out["changed"],
        parity_ok=True,
        output=out,
        label=LABEL,
    )
    s.add(w)
    s.commit()
    return _view(w)


def _view(w: WhatifRun) -> dict:
    return {
        "label": w.label,
        "id": w.id,
        "created": w.created.isoformat() if w.created else None,
        **{k: v for k, v in w.output.items() if k != "label"},
    }


def _get(s: Session, wid: int) -> WhatifRun:
    w = s.get(WhatifRun, wid)
    if w is None:
        raise HTTPException(404, f"unknown what-if {wid}")
    return w


@router.get("/{wid}")
def get(wid: int, s: DB) -> dict:
    return _view(_get(s, wid))


@router.get("/{wid}/export.json")
def export_json(wid: int, s: DB) -> Response:
    body = json.dumps(_view(_get(s, wid)), indent=1, default=str)
    return Response(
        body,
        media_type="application/json",
        headers={"X-RoboForge-Label": LABEL, "Content-Disposition": f'attachment; filename="whatif_{wid}.json"'},
    )


@router.get("/{wid}/export.csv")
def export_csv(wid: int, s: DB) -> Response:
    w = _get(s, wid)
    buf = io.StringIO()
    buf.write(f"# {LABEL}\n")
    wr = csv.writer(buf, lineterminator="\n")
    wr.writerow(
        [
            "item",
            "status",
            "original",
            "whatif",
            "flipped",
            "threshold",
            "original_threshold",
            "whatif_threshold",
            "value",
        ]
    )
    for i in w.output["items"]:
        conds = i["conds"] or [{}]
        for c in conds:
            wr.writerow(
                [
                    i.get("name") or i["key"],
                    i["status"],
                    i["original"],
                    i["rescored"],
                    i["flipped"],
                    c.get("threshold", ""),
                    json.dumps(c.get("original_threshold", "")),
                    json.dumps(c.get("whatif_threshold", "")),
                    c.get("value", ""),
                ]
            )
    wr.writerow(["verdict", "", w.output["verdict"]["original"], w.output["verdict"]["rescored"], "", "", "", "", ""])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"X-RoboForge-Label": LABEL, "Content-Disposition": f'attachment; filename="whatif_{wid}.csv"'},
    )
