# Brief for the RAG held-out question set author

You are writing the held-out test for **Ask RoboForge**, a question-answering system over the committed docs,
results and incident logs of five robot projects: gurdy2, gurdy3, gurdy4, humanoid, humanoid2
(`~/projects/<name>`, default branch HEAD). The builder (Claude) never sees your questions; they judge the system
once, at the end (3 runs). Please do not share them with the builder or discuss their content.

## Rules
1. Write questions only from **committed** files on the default branch (`git show HEAD:<path>`), mainly
   `docs/results/`, `docs/RESULTS.md`, `docs/incidents/incidents.jsonl`, `docs/*.md`, `README.md`.
   Not from untracked files, git-ignored logs, or held-out / blind suite definitions and ground-truth files.
2. Record the commit you read (`git rev-parse HEAD` per project) in `notes` or in a header line of `PINS`.
3. Commit the set **alone**: one commit that only adds `eval/heldout/rag_questions_v1.jsonl` and
   `eval/heldout/PINS` (sha256 of the jsonl: `sha256sum eval/heldout/rag_questions_v1.jsonl > eval/heldout/PINS`).
   Do this before stage S5 starts. After that the file is never edited; a fix means a new file `_v2`.
4. Do not tune questions to what you expect the system to do; ask what a person would really ask.

## Size and mix (suggested)
40-60 questions:
- ~70 % answerable: spread over all five projects (gurdy2 has no incident log); include
  "why did X fail" (incident root causes), number lookups (a measured value, a pass count), held-out vs dev
  results, and a few cross-project questions ("which projects had ... ?").
- ~30 % unanswerable: plausible questions whose answer is NOT in the committed sources (e.g. a metric that was
  never measured, a run that never happened). The correct behaviour is "not found in the sources".
- A few questions should name projects the way people talk ("Gurdy 4.0", "the humanoid").

## Format: one JSON object per line (`eval/heldout/rag_questions_v1.jsonl`)
```json
{"id": "H001",
 "question": "plain-language question",
 "answerable": true,
 "must_include": [
   {"type": "fact",   "text": "short phrase or keyword(s) that a correct answer must contain", "alternatives": ["synonym"]},
   {"type": "number", "value": 12.5, "tolerance": 0.1, "unit": "mm"}
 ],
 "gold_sources": [{"project": "gurdy4", "path": "docs/results/<file>.md", "lines": "10-24"}],
 "notes": "optional: why this question, commit read"}
```
- `answerable: false` -> `must_include` and `gold_sources` are empty lists.
- Keep `must_include` to the 1-3 essentials; a correct answer may say more.
- `gold_sources`: every file where the answer is stated (several are fine); `lines` is optional but helps the
  citation-accuracy metric.
- `id`s are unique, `H001`...

## How it is scored (for your information)
Answer accuracy (all `must_include` present, numbers within tolerance), citation accuracy (citations point to a
gold source and contain the cited fact), hallucination rate (numbers / entities not in the cited sources; target 0),
refusal correctness (unanswerable refused, answerable not refused). A keyword-search baseline without an LLM is
scored on the same set.

## Status of the sets
- `rag_questions_v1.jsonl`: **SPENT** on 2026-12-12 (S7, 3 runs; `docs/results/2026-12-12_s7_rag_heldout_v1.md`).
  Regression use only. A new claim needs `rag_questions_v2.jsonl`, written by you from this brief (new questions,
  not edits of v1), committed alone (the jsonl + its PINS line) before the code it judges runs on it.
