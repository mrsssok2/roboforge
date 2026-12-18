# RoboForge

![RoboForge demo: dashboard, project page, incident search with similar incidents, What-if Lab, Ask RoboForge](docs/media/roboforge_demo.gif)

RoboForge is a read-only logs and results hub for five robot projects: gurdy2, gurdy3, gurdy4, humanoid and humanoid2.
It imports their committed results, thresholds and incident logs into Postgres. Every number links back to the source
line it came from, and you can search incidents, re-score saved runs offline and ask questions answered with citations.

## Features
- **Dashboard.** Projects → runs → results, with runs split into Dev / Held-out / Practice / Mixed / Unknown tabs.
  Summary cards and charts: incidents per week, results per week, held-out pass counts. Every rendered number
  links to `/source/<project>/<path>#L<n>`, the committed line it was read from.
- **Incident explorer.** Postgres full-text search, a timeline, and similar incidents across projects by cosine
  similarity of CPU embeddings (bge-small, pgvector). Also groups of related incidents (threshold unvalidated, and
  labelled so in the UI).
- **What-if Lab.** Change a threshold and re-score a saved run offline, with no LLM. Every output is labelled
  **"WHAT-IF, not a result"**: in the API field, a UI banner, and the CSV/JSON export header. Outputs are stored
  only in RoboForge's own DB and never mixed into dashboard numbers. An adapter is enabled only after it reproduces
  the original verdicts with the original thresholds (parity gate).
- **Ask RoboForge (RAG).** Answers only from retrieved committed passages:
  - Retrieval: own BM25 plus bge-small cosine, fused with reciprocal rank fusion, top 8.
  - Generation: a local qwen2.5:7b. Every sentence must cite a source.
  - A deterministic **numeric guard** checks that every number in a sentence appears in a source that sentence
    cites. Otherwise the answer is retried once, then becomes "not found in the sources".
  - Weak retrieval also gives "not found in the sources".
  - A BM25 keyword baseline is built in for comparison.

Screenshots: [dashboard](docs/media/01_dashboard.png) · [charts](docs/media/01b_dashboard_charts.png) ·
[project](docs/media/02_project_gurdy4.png) · [incident search](docs/media/03_incident_search.png) ·
[similar incidents](docs/media/04b_similar_incidents.png) · [What-if](docs/media/05b_whatif_result.png) ·
[Ask](docs/media/06_ask_answer.png)

## Architecture
```mermaid
flowchart LR
  subgraph repos["5 robot repos (read-only, committed files only)"]
    g2[gurdy2]; g3[gurdy3]; g4[gurdy4]; h1[humanoid]; h2[humanoid2]
  end
  repos -- "git ls-files / show (allowlist, :ro mounts)" --> imp["importer + worker<br/>parsers, provenance, splits,<br/>chunking, bge-small embeddings (CPU)"]
  imp --> db[("Postgres 16 + pgvector")]
  db --> api["FastAPI<br/>dashboard, incidents, What-if, Ask"]
  api --> web["Next.js 16 UI"]
  subgraph rag["Ask RoboForge path"]
    ret["BM25 + cosine, RRF top 8"] --> bridge["host-side LLM bridge<br/>takes the shared GPU lock"]
    bridge --> ollama["Ollama on Windows<br/>qwen2.5:7b, unloaded after use"]
    ollama --> guard["numeric guard<br/>(every number in a cited source)"]
  end
  api --> ret
  guard --> api
```
- **GPU lock.** The bridge takes one GPU lock shared with the robot projects' jobs. Interactive questions load the
  model, answer, unload it and release the lock. Eval batches hold the lock once, keep the model loaded for the
  whole batch, then unload it.
- **Flags.** Every feature sits behind a flag in `config/flags.yaml`, default **off**; a test enforces this.

## Tech stack
| Part | Tools |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, psycopg 3 |
| Data | Postgres 16 + pgvector; fastembed (BAAI/bge-small-en-v1.5, ONNX on CPU) |
| LLM | Ollama, qwen2.5:7b, reached through a stdlib-only host bridge |
| Frontend | Next.js 16.5, React 19 |
| Tooling | Docker Compose; pytest, ruff, vitest, eslint; GitHub Actions CI |

## Run it
Needs Docker, plus the five project repos checked out under `~/projects/`; the worker mounts them read-only.
```bash
cp .env.example .env           # set POSTGRES_PASSWORD (secrets only in .env, which is git-ignored)
# one-off import of the committed project files
ROBOFORGE_FLAGS=importer,embeddings docker compose up -d
curl -X POST localhost:8000/api/import -d '{}' -H 'content-type: application/json'
# UI with the features turned on for this run (config/flags.yaml stays all-off)
ROBOFORGE_FLAGS=dashboard,embeddings,incident_explorer,whatif_lab,dashboard_charts docker compose up -d
# open http://127.0.0.1:3000 · API docs http://127.0.0.1:8000/api/docs
docker compose down            # keeps the DB volume
```
**Everyday use (all finished features on).** Start:
```bash
cd ~/projects/roboforge
ROBOFORGE_FLAGS=importer,dashboard,incident_explorer,embeddings,whatif_lab,split_refs,auto_import,activity_feed,dashboard_charts,dataset_test_split,ask_rag,llm_bridge \
  docker compose up -d
# Ask RoboForge only: start the LLM bridge if the shared GPU lock is free (it takes the lock per question)
[ "$(bash scripts/gpu_lock.sh status)" = free ] && scripts/llm_bridge.sh start
scripts/llm_bridge.sh status
# open http://127.0.0.1:3000
```
Stop:
```bash
cd ~/projects/roboforge
scripts/llm_bridge.sh stop     # stops only the bridge PID it started
docker compose down            # keeps the DB volume (never add -v)
```
- Ask RoboForge needs Ollama with `qwen2.5:7b` on the host. Without the bridge, every other page still works and Ask
  reports that the bridge is unavailable.
- `auto_import` polls each project's default branch every 5 minutes and re-imports only the projects that changed.
- S6 flags (`llm_*`) and `rag_index_logs` stay off.

The backend and frontend test commands are in `CLAUDE.md` section 8. The demo is regenerated by
`scripts/demo/make_demo.sh`: headless Chrome in a container, driven over the DevTools protocol.

## Results (measured; each number is from a committed report)
| What | Result | Source |
|---|---|---|
| S1 import provenance | Re-reading every stored value from git at its stored commit: **28,315 / 28,315 (100.0 %)** match (results 27,547; thresholds 364; incidents 404) | [s1_import](docs/results/2026-12-10_s1_import.md) |
| S2 number links | On 40 random run pages, **1,626 / 1,626** number cells link to a source line. Of 60 links followed, **60 / 60** show the value | [s2_dashboard](docs/results/2026-12-10_s2_dashboard.md) |
| S3 similar incidents | Top-1 neighbour in the same failure family for **6 / 10** sampled incidents. This is a by-hand judgement, not a metric | [s3](docs/results/2026-12-10_s3_embeddings_incidents.md) |
| S4 What-if parity | Original verdicts reproduced with the original thresholds: A1 (gurdy4) **8 / 8**, A3 (humanoid) **11 / 11**. Parity is a consistency gate, not a held-out measure | [s4_whatif](docs/results/2026-12-10_s4_whatif.md) |

### S7: Ask RoboForge on the held-out set (the judged result)
**The held-out set (v1).**
- 58 questions: 42 answerable, 16 unanswerable.
- Written by an independent author and committed before the RAG code was built. It was never used for tuning.
- Run 3 times (seeds 1, 2, 3) on a config frozen in a commit before the runs.
- Values are mean (min–max) over the 3 runs.

| Metric | RAG (Ask RoboForge) | BM25 baseline (top 3 passages) |
|---|---|---|
| Answer accuracy (42) | 0.603 (0.571–0.643) | **0.738** (0.738–0.738) |
| Citation accuracy (42) | 0.548 (0.524–0.571) | **0.595** (0.595–0.595) |
| Unanswerable questions answered (16) | **0.67** (0–1) | 7 (7–7) |
| Refusal correctness (58) | **0.925** (0.914–0.931) | 0.828 (0.828–0.828) |
| Numbers not in the cited sources (per answer given) | 0.009 (0–0.026): 1 instance | 0 (by construction: passages are copied verbatim) |
| Latency per question, mean | 8.88 s (8.61–9.07), model already loaded | 0.011 s |

**Reading.**
- RAG answers fewer held-out questions correctly than the keyword baseline, and the ranges do not overlap.
- RAG is much better at refusing questions the sources cannot answer.
- The baseline's "answer" is three whole passages: it passes when the right passage is among them, so a person still
  has to find the answer inside it.

**Main root causes.** All 26 failed questions have a root cause in the
[S7 report](docs/results/2026-12-12_s7_rag_heldout_v1.md).
- **Retrieval misses (15 failed runs):** the gold passage was not in the top 8. Cross-project questions also had no
  per-project share in the top 8 (6 more).
- **Correct content judged by strict scoring (25):** the cited passage states the answer but is not in the gold list,
  or the exact required term is missing. These stay failures.
- **Differing values in the sources (9):** the model picked a value other than the one asked for.
- **Incomplete answers (8).**
- **A guard bug in my server code (7 refusals, 6 of them correct answers):** source labels written inside the text
  were checked as identifiers.
- **The model cited the neighbouring source for a correct number (3).**
- Bugs are logged as incidents in [docs/incidents/incidents.jsonl](docs/incidents/incidents.jsonl) (RF-INC-0011 …
  0018).

**Held-out v1 is SPENT.** It is now only a regression set. Two of the bugs it found were fixed after S7:
- RF-INC-0015, in-text source labels;
- RF-INC-0017, a guard rounding rule that let "8" pass because "8.2" was cited.

Their only re-measurement is on the DEV sets ([report](docs/results/2026-12-18_postS7_fixes_dev.md)), labelled
**"DEV, after S7, not a held-out claim"**. The DEV sets never triggered either bug, so the effect of the fixes on
unseen questions is **not measured**. Any new claim needs a new held-out v2 set from the independent author.

## Limits and future work
- **S6 was not built (future work).** LLM incident summaries, group labels and What-if explanations exist only as
  flags, which stay off.
- **Retrieval** is the largest loss that does not depend on the model. Ideas, untested: per-project quotas for
  cross-project questions, better chunk boundaries. Any gain needs a new held-out set to claim.
- **Wrong-source citations:** the model sometimes cites the neighbouring passage for a correct number. The guard
  then refuses; the server never re-attributes a citation by design.
- **The guard checks numbers, not meaning.** It cannot catch a real number used in the wrong context, or a premise
  misread, such as a simulation model read as real hardware.
- **Answer style:** some answers keep a cosmetic residue "(sources: [" (RF-INC-0021, root cause not confirmed).
- **Coverage:** structured extraction from narrative markdown is partial (S1 coverage table). Everything is still
  searchable as text.
- **Hardware:** one 6 GB GPU shared with the robot projects. A cold Ask call adds about 34 s of model load
  (measured once in S5).

## Safety rules (enforced in code and tests)
- **Read-only importer.**
  - Only committed files from the default-branch HEAD, read with an allowlist of git subcommands (a test checks it).
  - The repos are mounted `:ro`.
  - Blind and held-out suite files of the robot projects are on a denylist and never read.
- **No tuning on held-out data.** Held-out sets are committed before the code they judge, pinned by sha256
  (`eval/heldout/PINS`) and checked by the runner. Tuning uses `eval/dev/` only, and a spent set never judges a fix.
- **What-if labelling.** "WHAT-IF, not a result" on every output; What-if results are never written to any project
  and never mixed into dashboard numbers.
- **Honest numbers.** Only measured values, each traceable to a committed report. Failures are never dropped from a
  mean. Every root cause found is logged as an incident record.
- **Secrets** come only from environment variables (`.env` is git-ignored; a test checks for committed secrets).
