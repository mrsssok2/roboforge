"""Re-score a stored eval run (run.json) with the current scorer: no retrieval, no LLM, no new run.
Usage (test image): python scripts/rescore_rag_run.py QUESTIONS RUN_JSON OUT_JSON"""

import json
import sys

from roboforge.rag.evalrun import load_questions
from roboforge.rag.score import aggregate, score_one

qs = {q["id"]: q for q in load_questions(sys.argv[1])}
run = json.load(open(sys.argv[2]))
out = {"meta": {**run["meta"], "rescored_from": sys.argv[2]}}
for system in ("rag", "baseline"):
    rows = [{**r, "score": score_one(qs[r["id"]], r["output"])} for r in run[system]["rows"]]
    out[system] = {"rows": rows, "summary": aggregate([r["score"] for r in rows])}
json.dump(out, open(sys.argv[3], "w"), indent=1)
print(json.dumps({s: out[s]["summary"] for s in ("rag", "baseline")}, indent=1))
