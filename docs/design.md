# RoboForge design (Step 1, 2026-12-09; approved 2026-12-09 with the decisions in section 13)

## 1. Goal
One read-only hub over five robot projects: every committed result and incident lands in one database with its
source (project, file:line, commit); a dashboard, an incident explorer, a RAG chat that answers only from those
sources, LLM summaries, and a What-if Lab that re-scores saved logs offline and never calls its output a result.

## 2. What the projects actually commit (surveyed 2026-12-09 with `git ls-files` / `git show` on HEAD only)

| project | branch @ HEAD | tracked files | text under docs/ (md/json/jsonl/txt/log/yaml/csv) | results docs | incidents.jsonl |
|---|---|---|---|---|---|
| gurdy2 | main @ 4c7d047 | 1754 | 431 files, 9.7 MB (63 md, 0.46 MB) | `docs/RESULTS.md` + 49 md in `docs/results/` + 1072 files in `docs/results/data/` (png, npz, txt, log, json) | **none committed** (only incident-graph code in `ops/incidents/`) |
| gurdy3 | main @ 10c0ea8 | 4500 | 2506 files, 76.3 MB (269 md, 1.57 MB) | 189 md in `docs/results/`; 3016 files in `docs/results/data/<campaign>/` incl. `tries.jsonl` + `summary.json` (15) | 115 records |
| gurdy4 | master @ bcc7e15 | 585 | 72 files, 0.7 MB (67 md) | 42 dated md (`2026-11-27_claw_mission_gazebo.md` ...), 2 json | 125 records |
| humanoid | master @ 349e3de | 626 | 254 files, 16.8 MB (23 md) | `docs/results/data/<run>/` (log, json `result.json`, yaml); `docs/*_thresholds.yaml` | 71 records |
| humanoid2 | master @ 2348e32 | 845 | 374 files, 34.4 MB (26 md) | 1 md (`stage2_round3.md`) + `docs/results/data/<run>/` + `docs/*_thresholds.yaml` | 93 records |

Findings that shape the design:
1. **Results are mostly narrative markdown** with embedded tables. gurdy4 docs have check tables
   (`check | value | threshold | ok`) and per-try tables; gurdy2/3 have comparison tables; humanoid* keep numbers
   in `result.json` / `summary.json` plus pre-registered `*_thresholds.yaml`. Structured extraction will be partial;
   everything is still searchable as text.
2. **Incident schemas differ per project** (same core fields `id, date, robot, symptom, logs, root_cause,
   evidence, fix_commit, test_added`):
   - `evidence`: gurdy3 = list of `{file, at_commit, line, text}` + `evidence_status`; gurdy4 = `{status, lines[]}`;
     humanoid* = free string ("partial: commit 846f427 ...").
   - `fix_commit`: list / string / "this commit"; `date`: `2026-11-27` or `2026-11-27T07:49Z`;
     ids: `INC-20261114-01`, `INC-2026-11-27-10`, `INC-0001` (so RoboForge ids are `<project>:<id>`).
   - extra keys in a few records (`decision`, `verification`, `next`, `held_out`, `note`): kept in `raw`.
3. **humanoid2 is a fork of humanoid**: its INC-0001..0071 are byte-identical to humanoid's, and many
   `docs/results/data` files are shared. Import both but mark copies `inherited_from` so counts and similarity
   search do not double-count.
4. **Many incidents cite git-ignored logs** (`results/...`, `rl_runs/...`, "git-ignored: derived from the
   operator's body"). Shown as "not committed", never read.
5. **Held-out material sits next to results.** Suite definitions/ground truth exist (gurdy3 `brain/eval/blind/*.yaml`,
   gurdy4 `ros2_ws/.../redteam_flight_heldout_v*.yaml`, `docs/data/lab4_air*/*_gt.json`, humanoid2
   `src/humanoid_rl/eval/walk_heldout*.yaml`, `heldout_pins.yaml`, `docs/*heldout*_brief.md`). Held-out run
   reports (`docs/results/*heldout*.md`) and held-out run data (gurdy3 `docs/results/data/vln_blind_v*/`,
   `vla_heldout_v1/`) also exist. See 3.3 for the rule (an open question for you).
6. **Three splits, not two**: dev, held-out, and "practice / NOT judged" (humanoid2 S6). Plus "unknown" when a doc
   does not say.
7. **Worktrees**: gurdy3 has 9 and gurdy4 13 worktrees on other branches / detached commits. RoboForge imports the
   default branch HEAD only (decision D2); worktree branches would be a separate later decision.
8. **Sizes are small for text**: all markdown together is ~3 MB; the bulk is logs and json data (gurdy3 76 MB).
   Binaries (png, npz, mp4, gif) are never imported, only listed.
9. `scripts/gpu_lock.sh` is byte-identical in gurdy3, gurdy4, humanoid, humanoid2 (GPU_LOCK_VERSION 2). RoboForge
   copies it unchanged.
10. Machine: RTX 4050 Laptop **6 GB VRAM**, WSL2 with **7 GB RAM**, 12 cores, Docker 29 + Compose v5, Python 3.14,
    no Node on the host (frontend builds in Docker / CI). Docker is **Docker Desktop** (WSL integration).
    **Ollama runs on Windows** (`ollama.exe`) and is not reachable from WSL over HTTP (NAT networking); humanoid
    reaches it through the Windows `curl.exe` (WSL interop). That stays as is (decision D4, section 13).

## 3. Importer

### 3.1 Read path (read-only by construction)
`GitReader(repo)` runs only `git ls-files | ls-tree | show | log | rev-parse | cat-file` with `GIT_OPTIONAL_LOCKS=0`
(so git never refreshes the index, which is a write). Repos are bind-mounted `:ro` into the importer container.
Every read is pinned to a commit: `import_commit = rev-parse <branch>`; files are read with
`git show <import_commit>:<path>`; `last_commit` per file = `git log -1 --format=%H <import_commit> -- <path>`.

### 3.2 What is read (`config/import.yaml`, allowlist)
- `docs/incidents/incidents.jsonl`, `docs/incidents/*.md`
- `docs/results/**/*.{md,json,jsonl,txt,csv,yaml}`, `docs/RESULTS.md`, `docs/*_thresholds.yaml`
- top-level `docs/*.md`, `README.md`, `CLAUDE.md` (context for RAG, not results)
- `.log` / `.out` files: listed with size; indexed for RAG only behind flag `rag_index_logs` (noisy, large).
- files > 2 MB: listed, not parsed (5 such files; e.g. humanoid* `teach1/analysis/b_record.jsonl`, 13.8 MB).
- never: binaries, code directories (`src/`, `brain/`, `ros2_ws/`, `scripts/`, `rl/`, ...), `third_party/`.

### 3.3 Denylist (never opened, enforced before `git show`; a test checks the list is applied)
Paths matching `(^|/)blind/`, `heldout.*\.ya?ml$`, `_gt\.json$`, `heldout.*_brief\.md$`, `heldout_format\.md$`,
`heldout_pins`, `suites/`, and any path the user adds. **Held-out RUN material (decision D1)**: the `.md`
REPORTS of held-out runs that already happened (e.g. gurdy4 `docs/results/*heldout*.md`) are imported; held-out
DATA folders (e.g. gurdy3 `docs/results/data/vln_blind_v*/`, `vla_heldout_v1/`) are listed by path + size + commit
only, their contents never read (`status = listed`, `skip_reason = heldout_data`); suite definitions and ground
truth are never opened.

### 3.4 Parsers (each returns rows + provenance; unparsed content is still chunked for RAG)
| parser | input | output |
|---|---|---|
| `incidents_jsonl` | one record per line | `incident` row, line = jsonl line; normalises evidence (3 shapes), fix_commit (list), date (ISO, keeps original), root-cause status (`confirmed / partial / not_confirmed / unknown` from `evidence_status`, `evidence.status`, or "NOT CONFIRMED"/"PARTIAL" prefixes) |
| `md_results` | results md | one `run` per doc (title, date from filename/heading, split); `result` rows from (a) check tables `check/value/threshold/ok`, (b) per-try tables, (c) headline verdicts like `**2 / 3 PASS**`; each with the exact line and quoted text |
| `json_summary` | `summary.json`, `result.json` | flattened numeric leaves (`can.success = 2`) with JSON path; line = line of the key in the committed text |
| `jsonl_tries` | `tries.jsonl` | per-try records kept as saved logs for the What-if Lab (not shown as results) |
| `thresholds_yaml` | `*_thresholds.yaml` | named thresholds with line, used by the What-if Lab and shown next to results |
- **Split** (`dev / heldout / practice / unknown`) from filename + heading + table keywords (`heldout`, `held-out`,
  `blind`, `dev`, `practice`, `NOT judged`). Ambiguous -> `unknown` (shown in its own column, never merged).
- **Dedup**: same `(path, blob sha)` or same incident JSON in humanoid and humanoid2 -> `inherited_from`.
- **Coverage report** after each import: per project, files seen / parsed / with >= 1 structured result / skipped
  (with reason). This is how we will know how partial the extraction is, measured not guessed.
- Background job: `POST /api/import` enqueues; the worker (same image, `nice -n 19`) is idempotent: a project whose
  `import_commit` did not change is skipped.

## 4. Data model (Postgres 16 + pgvector; SQLite only for unit tests)
```
project(id, name, repo_path, branch, import_commit, imported_at)
source_file(id, project_id, path, blob_sha, last_commit, import_commit, kind, bytes, n_lines,
            status[parsed|listed|skipped|denied], skip_reason, inherited_from_id)
run(id, project_id, source_file_id, name, date, split, suite_version, verdict, line)
result(id, run_id, name, value, unit, threshold, comparator, ok, try_index,
       source_file_id, line_start, line_end, quote)          -- every number carries file:line + quote
incident(id, project_id, ext_id, date, date_raw, robot, env, symptom, root_cause, root_cause_status,
         evidence jsonb, fix_commits text[], test_added, logs jsonb, source_file_id, line,
         inherited_from_id, raw jsonb)
chunk(id, source_file_id, line_start, line_end, text, kind, tsv tsvector, embedding vector(384))
incident_group(id, method, params, created) ; incident_group_member(group_id, incident_id, score)
llm_output(id, kind, input_hash, model, prompt_version, text, citations jsonb, guard_report jsonb, created)
whatif_run(id, created, adapter, target_run_id, changed_thresholds jsonb, parity_ok, output jsonb,
           label = 'WHAT-IF, not a result')                   -- CHECK constraint on the label
import_job(id, started, finished, status, project, counts jsonb, errors jsonb)
```
A source link is always `{project, path, line_start, line_end, commit}`; the UI renders it as
`gurdy4 docs/results/2026-11-29b_claw_dev_and_heldout_v3.md:18 @ a1b2c3d` and opens the source viewer.

## 5. API (FastAPI, `/api`, OpenAPI docs at `/docs`)
- `GET /projects`, `GET /projects/{p}/runs?split=`, `GET /runs/{id}` (results + sources), `GET /results?name=&project=`
- `GET /source/{project}/{commit}/{path}?lines=a-b` (text from the DB copy, highlighted lines; never from disk)
- `GET /incidents?q=&project=&status=&from=&to=`, `GET /incidents/{id}`, `GET /incidents/{id}/similar`,
  `GET /incidents/groups`, `GET /incidents/timeline`
- `POST /ask {question, project?}` -> `{answer, found, citations[], retrieval[], guard}` (flag `ask_rag`)
- `POST /llm/summarise/incident/{id}`, `POST /llm/groups/label` (flags `llm_incident_summary`, `llm_group_labels`)
- `GET /whatif/adapters`, `POST /whatif {adapter, run_id, thresholds}` -> always `label: "WHAT-IF, not a result"`
  (flag `whatif_lab`), `POST /whatif/{id}/explain` (flag `llm_whatif_explain`)
- `POST /import`, `GET /import/jobs`, `GET /health` (DB; from S5 also LLM bridge + gpu lock status)

## 6. Pages (Next.js + TypeScript, App Router)
- `/` projects overview: per project, runs and incident counts, last import commit, coverage.
- `/projects/[p]`: runs list with **separate Dev / Held-out / Practice / Unknown tabs**; pass/fail chips.
- `/runs/[id]`: results table; every number is a link to the source viewer; thresholds next to values.
- `/source/...`: file at commit with highlighted lines.
- `/incidents`: search box + filters, timeline (chart by date x project, colour = root-cause status),
  detail drawer with evidence, fix commits, "similar incidents" (cross-project) and groups.
- `/ask`: chat; each answer shows citation chips (project, file:line, commit) and a "sources used" panel; refusals
  shown plainly.
- `/whatif`: pick run + adapter, edit thresholds, see before/after verdicts; red banner "WHAT-IF, not a result";
  optional plain-words explanation.
Charts: Recharts. Tests: Vitest + Testing Library; one Playwright smoke test in CI (S2+).

## 7. Ask RoboForge (RAG) pipeline
**RAG** = retrieve the most relevant passages first, then let the LLM write an answer only from them. Example: for
"why did the claw mission fail in Gurdy 4.0?" it fetches the gurdy4 claw docs and incident records, and the model
must quote those.
1. **Chunking**: markdown by heading section, split to ~350 tokens with 50-token overlap, keeping line ranges;
   one chunk per incident record; json summaries flattened to `path: value` lines; tables kept whole when < 350 tokens.
   Estimated corpus: ~3 MB md + incidents -> roughly 5-10 k chunks (ESTIMATE; S3 measures it).
2. **Embedding**: `BAAI/bge-small-en-v1.5` (384-d) via fastembed (ONNX, CPU, `nice -n 19`). CPU keeps the GPU free
   for Ollama and needs no GPU lock. An **embedding** is a vector so that similar texts are close; e.g. "claw dropped
   the box" lands near "box lost at takeoff" even with no shared words.
3. **Store**: pgvector inside the same Postgres (one service fewer than Qdrant; RAM is 7 GB).
4. **Retrieval (hybrid)**: BM25-style full-text (Postgres `ts_rank_cd`) + vector cosine, fused with reciprocal rank
   fusion (RRF: score = sum of 1/(60 + rank) over both lists), top 8. Project aliases ("Gurdy 4.0", "gurdy 4",
   "G1 humanoid v2") map to a project filter when the question names one.
5. **Weak-retrieval gate**: if the best fused score / vector similarity is below a threshold (tuned on the DEV set
   only), answer "not found in the sources" without calling the LLM.
6. **Generation**: qwen2.5:7b on Windows Ollama through the LLM bridge (section 8.1), temperature 0.2, fixed seed
   per run, `keep_alive: 0`, under the GPU lock.
   Prompt: numbered sources `[S1]..[S8]` with project/file:line/commit; answer only from them; every sentence cites
   `[S#]`; if the sources do not answer, output exactly `NOT_FOUND`. JSON output `{found, answer, citations}`.
7. **Guard (deterministic, after the LLM)**: every cited id exists; every number in the answer (normalised: units,
   %, ranges) appears in at least one cited chunk; at least one citation per sentence. Fail -> one retry with the
   violations listed -> still failing -> "not found in the sources" (and the guard report is logged). This is what
   makes "never invent numbers" checkable rather than hoped for.
8. Response maps `[S#]` to `{project, path, line_start, line_end, commit}`.

## 8. LLM uses (all default-off, cached in `llm_output` by input hash + model + prompt version)

### 8.1 How RoboForge reaches Ollama (decision D4; built and checked at S5, not needed for S0-S4)
Reuse humanoid's working method, change nothing on Windows: POST the JSON body on stdin to
`/mnt/c/Windows/System32/curl.exe ... http://127.0.0.1:11434/api/...` (WSL interop), under `~/projects/.gpu_lock`,
`keep_alive: 0`, then `ollama.exe stop <model>` before the lock is released. Consequence: `curl.exe` cannot run
inside a Linux container, so all LLM calls go through a small **host-side LLM bridge** process in WSL
(`backend/roboforge/llm/bridge.py`). It takes the GPU lock with real host pids (which also avoids the
container-pid-namespace problem of the shared lock) and records model, seed, timing and lock owner.
- Batch jobs (incident summaries, eval runs) run on the WSL host as CLI commands that use the bridge directly and
  write to Postgres through its published port `127.0.0.1:5432`. This path certainly works.
- Interactive `/ask` from the API container needs the container to reach the bridge; with Docker Desktop that route
  (`host.docker.internal` -> Windows -> WSL localhost forwarding) is UNVERIFIED. S5 checks it; fallback: run the API
  on the WSL host for the Ask feature. No Windows or `.wslconfig` change in any case.

- **Incident summary** (gemma3:4b, faster): 2-3 plain sentences from the incident record only, with the same guard.
- **Similar-incident grouping**: done WITHOUT the LLM (embedding cosine + agglomerative clustering, threshold set
  on dev); the LLM only writes a short group label + common cause, citing member incidents.
- **What-if explanation** (qwen2.5:7b): explains a What-if diff in plain words, only from the diff table; output keeps
  the WHAT-IF label.
- Batches (summarise all incidents) take the GPU lock once for the batch; interactive calls use
  `GPU_LOCK_TIMEOUT=20` and return "GPU busy (held by OWNER)".

## 9. What-if Lab rules
1. Inputs: only saved, committed, imported data (DB copies). Never runs a simulator or a project script.
2. Adapters are explicit per format; v1 candidates (chosen at S4 by what the import actually yields):
   A1 gurdy4 check tables (`value` vs `threshold`, comparator inferred from the original `ok` column);
   A2 gurdy3 `grasp_test` `tries.jsonl` / `summary.json` (e.g. yaw-error, time thresholds);
   A3 humanoid* `result.json` vs `*_thresholds.yaml`.
3. **Parity gate**: re-scoring with the ORIGINAL thresholds must reproduce every original verdict; otherwise the
   adapter is refused for that run ("cannot re-score: parity failed at row X"). Rows with `inf`, missing values or
   an ambiguous comparator are "not re-scorable", never guessed.
4. Every output (API, UI, CSV/JSON export, LLM explanation) carries `WHAT-IF, not a result`; stored only in
   `whatif_run`; never shown in dashboard numbers; never written to any project (no code path can: the only project
   access is `GitReader`).
5. A What-if can show "this run would have passed with threshold X"; it never claims a robot behaviour.

## 10. Evaluation plan
**Sets**
- `eval/heldout/rag_questions_v1.jsonl`: written by an INDEPENDENT AUTHOR (not Claude, decision D3) from the brief
  `docs/rag_heldout_format.md`, committed alone (one commit, only `eval/heldout/`) before S5 starts; sha256 pinned in
  `eval/heldout/PINS` in that commit. Claude never opens it. Suggested size 40-60 questions: ~70 %
  answerable (per project, incident "why", number lookups, cross-project), ~30 % unanswerable (plausible but not in
  the sources). Format per line: `{id, question, answerable, must_include: [facts / numbers with tolerance],
  gold_sources: [{project, path}], notes}`.
- **`rag_questions_v1.jsonl` is SPENT** (used for S7 on 2026-12-12, 3 runs, report
  `docs/results/2026-12-12_s7_rag_heldout_v1.md`). From now on it is a REGRESSION set only: it may show that a
  change did not break what worked, but it can never support a new claim or judge a fix. Any new claim about Ask
  RoboForge needs a new set (`rag_questions_v2.jsonl`) from the independent author, committed alone before the
  code it judges runs on it.
- `eval/dev/rag_questions_dev.jsonl`: ~15 questions written by Claude, used for tuning; 1 dev run.

**Metrics** (all automatic, failures also read by hand)
- answer accuracy: answerable question, all `must_include` items present (numbers within tolerance).
- citation accuracy: share of citations that point to a gold source file AND whose cited lines contain the cited
  fact/number.
- hallucination rate (target 0): share of answers with any number or entity not present in the cited chunks
  (numeric part automatic; named-entity part checked by hand on failures; reported separately).
- refusal correctness: unanswerable -> refused (true refusal); answerable -> not refused; report both rates.
- also: latency (s/question, includes model load with keep_alive 0).

**Baseline**: BM25 only, no LLM: answer = top-3 passages, refusal when the top BM25 score is under a dev-tuned
threshold. Scored with the same metrics (accuracy = facts present in the returned passages).

**Runs**: dev 1 run (S5). Held-out 3 runs at S7 (seeds 1, 2, 3, temperature 0.2, same config frozen in a commit
before run 1), reported as mean, range, and every failure with its root cause (incident records where it is a bug).
Not run / limits are listed in the report.

## 11. Stages (each: plan shown -> approval -> build -> tests -> local commit)
Status: S0 done 2026-12-09; S1 + S2 + S3 + S4 done 2026-12-10 (docs/results/2026-12-10_s1_import.md, _s2_dashboard.md, _s3_embeddings_incidents.md, _s4_whatif.md); S5 done 2026-12-12: 3 DEV runs (docs/results/2026-12-12_s5_rag_dev.md, _dev_v2.md, _dev_v3_freeze.md; last: RAG answer accuracy 8/11, baseline 9/11 on 14 new questions); config FROZEN for S7 in 663c38c (config/rag.frozen, code 5680604); S7 held-out v1 run 2026-12-12 (docs/results/2026-12-12_s7_rag_heldout_v1.md; RAG answer accuracy mean 0.603, baseline 0.738); held-out v1 SPENT. Post-S7 (2026-12-18): fixes RF-INC-0015 / 0017 (6f3eda5, 731c935), DEV re-run only (docs/results/2026-12-18_postS7_fixes_dev.md; DEV, not a held-out claim). **S6 skipped: future work** (not built; its flags stay off).
| stage | content | exit check |
|---|---|---|
| S0 | repo skeleton (backend/, frontend/, config/flags.yaml + flag test, scripts/gpu_lock.sh copy + test, import.yaml, docs/incidents/incidents.jsonl), Docker Compose (postgres+pgvector, api, worker, web), GitHub Actions CI (pytest, vitest, lint). No Ollama work (D4) | `docker compose up` healthy; CI green locally (act not needed: same commands) |
| S1 | importer: GitReader, allow/denylist, 5 parsers, provenance, splits, dedup, coverage report | unit tests on fixtures; full import of the 5 projects with counts + coverage table |
| S2 | API + dashboard pages (projects, runs, results, source viewer, split tabs) | every rendered number links to a source line (test) |
| S3 | chunking + embeddings, incident explorer (search, timeline, similar, groups) | similar-incident spot check on 10 incidents (by hand, reported) |
| S4 | What-if Lab (adapters, parity gate, labels; no LLM) | parity 100 % on original thresholds for every enabled adapter; label tests |
| S5 | LLM bridge (8.1) check, RAG + BM25 baseline + eval harness + Ask page; **gate: the independent author's held-out set is committed (alone) before S5 starts** | 1 dev run (RAG + baseline) reported |
| S6 (**future work**, not built) | LLM features: incident summaries, group labels, What-if explanation, with the guard | dev spot checks; guard rejections counted |
| S7 | held-out: 3 runs RAG + baseline, report (mean, range, failures + root causes), README with honest limits | report committed |

## 12. Risks
| risk | mitigation |
|---|---|
| Ollama (Windows) reachable only via `curl.exe` interop, not from containers | host-side LLM bridge (8.1); batch jobs on the host; Ask route checked at S5 with a host-API fallback; no Windows / WSL networking changes |
| 7 GB WSL RAM: Postgres + API + worker + Next.js + embeddings | pgvector not Qdrant; embedding in the worker only; Next.js prod build in compose; measure at S0 |
| 6 GB VRAM: qwen2.5:7b (~4.7 GB Q4) is near the limit; keep_alive 0 adds ~5-15 s load per question (ESTIMATE) | one model at a time under the lock; latency reported honestly; gemma3:4b for summaries |
| GPU lock from inside a container (pid namespaces: other projects cannot `kill -0` our pid) | only the host-side LLM bridge takes the lock; no container ever does |
| Narrative markdown -> partial structured extraction | coverage report; everything still RAG-searchable; no invented structure |
| Small model ignores citation format / makes up numbers | JSON output + deterministic guard + refusal fallback; measured as hallucination rate |
| Builder exposure to held-out questions | Claude never opens `eval/heldout/`; runner reads it; pinned hash; set committed before S5 |
| Held-out suite leakage from the source projects | denylist before any read; held-out run data metadata-only until approved |
| Duplicate humanoid / humanoid2 content skews counts and similarity | `inherited_from` dedup |
| Privacy: humanoid* body-derived data (some committed analysis files) | not parsed beyond size cap; listed only; ask before indexing |
| Python 3.14 on host lacks wheels (onnxruntime etc.) | backend pinned to Python 3.12 in Docker and CI |
| Mixed date / id formats | normalised fields + raw kept; ids namespaced `<project>:<id>` |

## 13. Decisions (user, 2026-12-09)
- D1 held-out material: import held-out REPORTS; list held-out DATA folders by path + size only; never open suite
  definitions or ground-truth files (section 3.3).
- D2 branches: default branch HEAD only; worktree branches maybe later, as a separate decision.
- D3 RAG held-out set: written by an independent author (not Claude) from `docs/rag_heldout_format.md`, committed
  alone before S5; Claude never opens it.
- D4 Ollama: do NOT change Windows `OLLAMA_HOST` or `.wslconfig` networking. Reuse humanoid's method (Windows
  Ollama via `curl.exe` from WSL, under the GPU lock, unload after) in S5/S6, checked then (section 8.1).
- D5 (2026-12-10): build S1-S4 without waiting between stages; each stage's plan is written into section 14 first
  (pre-approved while it stays inside this design: no GPU services, no Ollama, no changes to the source projects).
  STOP before S5, anything needing the GPU / Ollama / `~/projects/.gpu_lock`, any push, or a big design change.

## 14. Stage build plans

### S1 importer (approved 2026-12-09)
- **Tables** (migration 0002): `project, source_file (+ text for parsed files), run, result, threshold, incident,
  import_job`. `result` keeps `value` (float), `value_text` (the token as written), `unit`, `name`, `split`
  (from the nearest heading, else the run's), `line_start/line_end`, `quote` (the source line). `threshold` = named
  values from `*_thresholds.yaml` with their line (from the YAML node marks). Postgres-only types (JSONB, ARRAY).
- **GitReader**: subprocess git with an allowlist (`rev-parse, ls-tree, cat-file, log`), env `GIT_OPTIONAL_LOCKS=0`,
  `-c core.fsmonitor=false -c safe.directory=*`. Lists files from the commit tree (never the working folder, so
  untracked files are unreachable). `read(path)` refuses denied and held-out-data paths and anything outside the
  allowlist. Contents via one `cat-file --batch` process; last commit per path from one `git log --name-only` pass.
- **Path classes** (config/import.yaml): `denied` (never read, not even listed by name in the UI; counted only),
  `heldout_data` (path + size + commit), `parse` (allowlist, <= 2 MB), `list_only` (logs, large files), `ignored`
  (outside docs: code etc., not stored).
- **Parsers**:
  - `incidents`: 1 record per jsonl line; root-cause status ONLY from the project's own labels
    (gurdy3 `evidence_status` full/partial, gurdy4 `evidence.status` complete/partial, humanoid* evidence string
    starting "partial", root_cause prefixes NOT CONFIRMED / PARTIAL / UNKNOWN) else `unstated`.
  - `markdown`: results docs in `docs/results/**.md` + gurdy2 `docs/RESULTS.md` = one run each. Pipe tables: a cell
    is a result only if it IS a number expression (number(s) + unit words, e.g. `12.5 mm`, `83 / 57 / 43 %`,
    `2/3`); numbers inside prose cells are skipped. Name = `row label / column header`. Check tables
    (`check|value|threshold|ok`) also store threshold, ok, and the comparator when the original verdict makes it
    unambiguous. Bold verdicts (`**2 / 3 PASS**`, `**FAIL**`) give the run verdict.
  - `json_summary`: `summary.json`, `result.json`, `*_summary.json`, `metrics.json` = one run per file; numeric
    leaves (max 400 per file, the rest counted as truncated), line from a position-tracking JSON scan.
  - `thresholds_yaml`: numeric leaves of `docs/*_thresholds.yaml` with line.
  - other parsed text (json/jsonl/txt/csv/yaml, other md): stored as text (source viewer, RAG in S3), no results.
- **Split** (dev / heldout / practice / unknown, run may be `mixed`): keywords in filename, title and headings
  (`held-out|heldout|held out|blind` / `\bdev\b|dev run|dev set` / `practice|not judged`).
- **Dedup**: `fork_of` in import.yaml (humanoid2 -> humanoid): same path + blob sha -> `inherited_from`; identical
  incident JSON -> `inherited_from`. Counts are shown with and without inherited rows.
- **Worker**: `worker` service (same image, `nice -n 19`), repos mounted `:ro` at `/projects/<name>`; claims
  `import_job` rows with `FOR UPDATE SKIP LOCKED`; refuses jobs while flag `importer` is off; skips a project whose
  commit is unchanged (unless `force`); re-import = delete that project's rows + insert, in one transaction.
  API: `POST /api/import {project|null, force}` (409 when the flag is off), `GET /api/import/jobs`.
- **Provenance check** (`python -m roboforge.importer provenance`): for EVERY result, threshold and incident,
  re-read the file from git at the stored commit (not from the DB copy) and check that the stored line still holds
  the quote and the number token (`value_text`), and that the incident line parses to the same id. Target 100 %;
  each miss is an RF incident.
- **Tests**: throwaway git repos built inside the tests (denied / untracked / held-out data files never read; repo
  bytes unchanged after import; non-allowlisted git subcommand refused); parser unit tests on synthetic snippets;
  DB tests on a separate `roboforge_test` database.
- **Report**: `docs/results/2026-12-10_s1_import.md` from the DB (counts, coverage, provenance, timings, memory).

### S2 dashboard (pre-approved under D5; inside the design)
- **Flag** `dashboard`: the read API answers 409 while it is off; pages then show "feature `dashboard` is off".
- **API** (read-only, Pydantic responses; every number carries a `source` object
  `{project, path, line, commit, url}` built in ONE function, so no endpoint can forget it):
  - `GET /api/projects`: per project commit, import time, files per class, coverage, runs per split, results,
    incidents (all / not inherited).
  - `GET /api/projects/{name}/runs?split=&q=&limit=&offset=`: runs with split, verdict (+ source), date
    (+ date_source), result count.
  - `GET /api/runs/{id}?split=&limit=&offset=`: run + results (value, unit, threshold, ok, split, quote, source).
  - `GET /api/source/{project}/{path}`: the committed text from the DB (never from disk) with commit, last commit,
    status; `listed` / `heldout_data` files return metadata only with the reason.
- **Pages** (server components, data fetched per request inside `<Suspense>`, so `curl` of a page returns the
  rendered tables): `/` projects overview; `/projects/[name]` runs in separate tabs Dev / Held-out / Practice /
  Mixed / Unknown (counts on each tab, never merged); `/runs/[id]` results table grouped by the result's own split,
  every number a link to `/source/[project]/[...path]?commit=…#L<line>`; `/source/...` numbered lines, the cited line
  highlighted, header with commit + "committed content as imported".
- **Tests first**: API tests (flag off -> 409; every result / verdict has a source whose line exists in the stored
  text; held-out data file -> metadata only; unknown run -> 404); component tests (every numeric cell in the results
  table is inside a source link; split tabs never mix runs); `curl` of each page after `docker compose up`.
- Not in S2: charts (incident timeline is S3), search across projects, auth (the stack binds to 127.0.0.1 only).

### S3 embeddings (CPU) + incident explorer (pre-approved under D5; inside the design)
- **Embedding model**: `BAAI/bge-small-en-v1.5` (384-d) via fastembed (ONNX Runtime, CPU only, no GPU, no
  Ollama, no gpu_lock). Downloaded once into a docker volume (`models`); model name + fastembed version stored
  with every vector. Runs only in the worker, under `nice -n 19`, flag `embeddings`.
- **Chunks** (migration 0004: `chunk` with line range, heading, `tsv` full-text column + GIN index, `embedding
  vector(384)` + HNSW cosine index): results / docs markdown split at headings into <= ~1400-char pieces (about
  350 tokens; a char budget, not a tokenizer count) with 2 overlap lines; ONE chunk per incident record (symptom +
  root cause + robot/env, line = its jsonl line); summary json + thresholds yaml as `key: value` line blocks. Files
  inherited byte-identical from the parent project (humanoid2) are not chunked again. Other stored data files
  (json/jsonl/txt/csv) are NOT chunked in S3 (S5 may add them after the dev set shows a need).
- **Jobs**: `import_job.kind` = `import | embed`; an import of a project (when `embeddings` is on) enqueues an embed
  job for it; `POST /api/embed {project?}`.
- **Incident explorer** (flag `incident_explorer`):
  - `GET /api/incidents?q=&project=&status=&from=&to=&include_inherited=` keyword search with Postgres full text
    (`websearch_to_tsquery`, ranked), filters, paging;
  - `GET /api/incidents/{id}`: full record, evidence, fix commits, source link to its jsonl line, inherited-from;
  - `GET /api/incidents/{id}/similar?k=5`: cosine nearest neighbours across ALL projects (pgvector), inherited
    copies excluded, scores shown;
  - `GET /api/incidents/timeline`: counts per ISO week x project x root-cause status;
  - `GET /api/incidents/groups`: groups from `python -m roboforge.embed groups` (average-linkage clustering on
    cosine similarity of the incident vectors, NO LLM; threshold fixed in the command (0.90, UNVALIDATED: kept by user decision 2026-12-10 and labelled "unvalidated" in UI + docs), groups of size >= 2 stored
    with method + threshold). No labelled data exists to tune the threshold: it is reported as unvalidated, with
    the group-size distribution and a by-hand look at groups.
- **Pages**: `/incidents` search + filters + timeline chart (weekly counts stacked by project) + result list;
  `/incidents/[id]` detail with source link, evidence, similar incidents (score), group.
- **Exit check**: by-hand spot check of the top-3 similar incidents for 10 random incidents (my judgement, reported
  as such, not a metric); embedding time and worker memory measured.

### S4 What-if Lab (pre-approved under D5; inside the design, no LLM)
Adapters chosen from what the S1 import yields (DB survey 2026-12-10):
- **A1 gurdy4 check tables** (`result.kind = check`, 99 rows): a row is re-scorable only with a numeric value, a
  numeric threshold, the original `ok`, and a comparator inferred at import (43 rows). value == threshold with `ok`
  (31 rows) = ambiguous comparator -> "not re-scorable"; no `ok` (25) -> "not re-scorable: no original verdict".
  Run verdict = all rows ok; it is re-scored only if every check row of that run is re-scorable.
- **A3 humanoid* `result.json`** (29 files with their own `thresholds` block, per-check `pass`, `verdict`): explicit
  rule table per family in `config/whatif.yaml` (check name pattern, value path inside the check, threshold key,
  comparator), written from the family's committed `*_thresholds.yaml` comments. v1 families: `legs1`
  (legs_sway) and `teach1`; other families listed as "no adapter rules yet". The original thresholds are the run's
  own `thresholds` block (what the run actually used), not today's yaml.
- **A2 gurdy3 `tries.jsonl` DROPPED for v1**: the committed records hold reply text and poses but no
  threshold/verdict pair; re-scoring would mean re-implementing gurdy3's judge (not a re-score of saved verdicts).
- **Parity gate** (design 9.3): before any What-if, re-score with the original thresholds; every re-scorable item
  AND the run verdict must reproduce exactly, else 409 "cannot re-score: parity failed at <item>". A `parity`
  report command lists, per adapter, runs passing parity / runs tried, every failure with its item.
- **API** (flag `whatif_lab`): `GET /api/whatif/adapters`, `GET /api/whatif/runs?adapter=` (runs + parity status),
  `GET /api/whatif/runs/{adapter}/{run_id}` (items + original thresholds), `POST /api/whatif {adapter, run_id,
  thresholds}` -> stored `whatif_run` (migration 0005; CHECK constraint label = 'WHAT-IF, not a result'),
  `GET /api/whatif/{id}`, `GET /api/whatif/{id}/export.csv|.json` (label in the header / first field).
- **Page** `/whatif`: pick adapter + run, edit thresholds, before/after per item, red banner "WHAT-IF, not a
  result" above everything; never linked from dashboard numbers.
- **Tests**: parity on synthetic runs (pass + deliberately broken rule -> refused), comparator edge cases (equality,
  inf, missing -> not re-scorable), label present on every API response + export + DB constraint, no write path to
  projects (the What-if module imports nothing from `importer.gitreader`), flag gate.
- **Exit check**: parity 100 % on every run an adapter claims (any failure -> rule fixed or run excluded with the
  reason, reported; incident record if it is a bug), one hand-checked What-if per adapter.

### Decisions after S4 (user, 2026-12-10)
- Incident grouping threshold 0.90: kept; labelled "unvalidated" in the UI (groups page, incident page) and docs.
- What-if Lab: add A3 rules for the remaining humanoid result.json families AFTER S5 (not before), with the same
  parity gate; each family labelled with how its rules were written.

### UI + live update (user request 2026-12-10, before S5; CPU only)
- **Split fix** (flag `split_refs`): see commits c828939..; every run records `split_source` + `split_reason`.
- **Overview** (flag `dashboard_charts`): `GET /api/overview` -> cards (results, own incidents, runs per split),
  results per ISO week x project (by run date), incidents per week x project, held-out headline verdicts that are
  machine-readable ("a / b PASS" verdict rows; only gurdy4 has them, the chart says so), each with its source line.
- **Activity** (flag `activity_feed`): every import stores per-project `delta` (results / own incidents / runs vs the
  previous import) and `previous_commit`; the worker writes `import_job.progress` (phase, files done/total, numbers
  checked) from a separate connection while it runs; after each changed project a provenance check runs and its
  ok/checked is stored. `GET /api/activity` (feed from finished jobs), `GET /api/status` (last update, running job
  + progress). Pages show "last updated X min ago".
- **Auto import** (flag `auto_import`): every 300 s the worker resolves each project's default-branch HEAD
  (read-only `git rev-parse`) and queues an import (trigger `auto`) only for projects whose HEAD differs from the
  imported commit and that have no queued/running import. Granularity is the project (a changed project is
  re-imported whole; unchanged projects are not touched).
- **UI shell**: dark theme, left sidebar (Projects, Incidents, What-if Lab, Ask = "S5, not built"), active page
  highlighted, one accent colour, text contrast >= 4.5:1 (checked by a test), coloured split tags with text,
  wider layout, phone width (sidebar becomes a top bar). Presentation only, so not behind a flag; every new DATA
  view (cards, charts, feed, progress, last updated) is behind its flag and shows nothing when the flag is off.

### S5 Ask RoboForge (approved 2026-12-12)
Gate checked 2026-12-12 without opening the set: 57a0424 adds only `eval/heldout/PINS` + `eval/heldout/rag_questions_v1.jsonl`;
`sha256sum -c eval/heldout/PINS` OK; unchanged since. Decisions (user): own BM25 for the keyword side AND the
baseline; DEV set ~20 questions committed alone before any tuning; Ask on the WSL host only if the container cannot
reach the bridge (checked 2026-12-12: a container on `roboforge_default` reaches a server bound to WSL 127.0.0.1 via
`host.docker.internal`, so Ask stays in the API container); batch runs take the GPU lock ONCE and keep the model
loaded for the whole batch, then `ollama stop` + release; interactive calls keep `keep_alive: 0`.
- **LLM bridge** `backend/roboforge/llm/bridge.py` (stdlib only, runs on the WSL host, 127.0.0.1:8765): holds the
  shared lock through a bash child that sources `scripts/gpu_lock.sh` (`gpu_lock_acquire OWNER TIMEOUT`; closing
  its stdin releases); Ollama via `curl.exe` (body on stdin) and `ollama.exe stop`. Interactive: lock timeout 20 s
  -> "GPU busy (held by ...)". Batch: `/batch/start` -> `/batch/generate`... -> `/batch/end`; an idle batch is
  ended after 30 min so a crashed runner never keeps the GPU. One LLM call at a time. Every call logged (model,
  seed, mode, lock owner, durations) to `var/llm_bridge.jsonl` (git-ignored).
- **Retrieval** `backend/roboforge/rag/`: own BM25 (Okapi, k1 1.2, b 0.75) + bge-small cosine, RRF k=60, top 8,
  project aliases (`config/project_aliases.yaml`), humanoid2 inherited copies dropped unless humanoid2 is named,
  each source carries its split. Weak-retrieval gate tuned on DEV only.
- **Generation**: qwen2.5:7b, temperature 0.2, seed, JSON `{found, answer, citations}`, cached in `llm_output`.
- **Guard**: cited ids exist, a citation per sentence, every number / ID in the answer appears in a cited source;
  one retry with the violations, then "not found in the sources".
- **Baseline**: same BM25, top 3 passages, refusal under a DEV-tuned score threshold.
- **Eval** `eval/run_rag.py` (dev | heldout; heldout refuses unless PINS matches, tree clean, config frozen; S7 only).
- **Flags**: `ask_rag` (page + `/api/ask`), new `llm_bridge` (any LLM call). Order: bridge, DEV set (alone),
  retrieval + baseline, generation + guard, eval runner, Ask page, 1 dev run (lock free, no Gazebo), report.
