# RoboForge: rules for Claude (read before every task)

RoboForge is a logs + results hub for the robot projects gurdy2, gurdy3, gurdy4, humanoid and humanoid2:
importer -> Postgres -> FastAPI -> Next.js dashboard, incident explorer, Ask RoboForge (RAG) and What-if Lab.
Design, data model and stages: `docs/design.md`. Stage status: the "Stages" table in `docs/design.md`.

## 1. Source projects are READ-ONLY
- `~/projects/{gurdy2,gurdy3,gurdy4,humanoid,humanoid2}` (and their worktrees `gurdy3-*`, `gurdy4-*`): never edit,
  build, `cd` into to run scripts, or run anything that writes there (no `git checkout`, `git fetch`, `git gc`,
  `git worktree`, builds, tests, docker builds with them as the context).
- Import the default branch HEAD only (gurdy2 `main`, gurdy3 `main`, gurdy4 `master`, humanoid `master`,
  humanoid2 `master`); worktree branches are out of scope until the user decides otherwise.
- Read only COMMITTED content, only with `git ls-files / ls-tree / show / log / rev-parse / cat-file`, always with
  `GIT_OPTIONAL_LOCKS=0`. In Docker the repos are mounted `:ro`. The importer's `GitReader` enforces the allowlist
  of subcommands (a test checks it).
- Never read untracked or git-ignored files (e.g. `results/`, `rl_runs/`): incidents that cite them show
  "not committed".
- NEVER open blind / held-out SUITE files (suite definitions, ground truth, briefs): see the denylist in
  `config/import.yaml` (design section 3.3). Reports (`.md`) of held-out runs that already happened ARE imported;
  held-out DATA folders are listed by path + size only, never read.

## 2. Flags
- Every feature is behind a flag in `config/flags.yaml`, default OFF. `tests/test_flags.py` fails if a flag is
  missing, not boolean, or not `false` (exceptions need a user decision recorded next to the flag).
- A flag is turned on per run / per test; it becomes default-on only after its held-out test passed AND the user agreed.

## 3. Held-out evaluation
- Held-out test sets (RAG questions, What-if parity sets) are committed BEFORE the code they judge runs on them,
  and are never used for tuning. Their sha256 is pinned in `eval/heldout/PINS`; the runner refuses a changed file.
- The RAG held-out question set is written by an independent author (never Claude) from
  `docs/rag_heldout_format.md` and committed alone before S5. Claude NEVER opens
  `eval/heldout/` (no cat / read / grep / print of its contents); only the eval runner reads it, and only at S7.
- Tuning (retrieval threshold, prompts, chunk size) uses `eval/dev/` only. Dev: 1 run. Held-out: 3 runs at the
  end, reported as mean, range (min-max) and every failure with its root cause. A spent held-out set is never re-used
  to judge a fix; a fix needs a new set.

## 4. Honest limits
- Report only measured numbers, each with its source (file:line, commit or run id). Say what was NOT run.
  Label estimates "ESTIMATE". Never round a fail into a pass; never drop a failed run from a mean.
- Ask RoboForge answers only from retrieved sources with citations; when retrieval is weak it says
  "not found in the sources". It never invents numbers (a numeric-grounding check enforces this).
- What-if outputs are labelled "WHAT-IF, not a result" everywhere (API field, UI banner, export header), are
  stored only in RoboForge's own DB and are never written to any project or mixed into dashboard numbers.

## 5. Incidents
- `docs/incidents/incidents.jsonl`: whenever a root cause is found (bug, failed run, wrong number), append one
  record: `id` (RF-INC-NNNN), `date` (ISO), `component`, `symptom`, `logs`, `root_cause` (or "NOT CONFIRMED: ..."),
  `evidence` (list of {file, line, commit, text}), `fix_commit`, `test_added`. Never rewrite old records; correct
  with a new record that references the old id.

## 6. GPU / CPU jobs and processes
- One heavy GPU job at a time across ALL projects: `~/projects/.gpu_lock` via `scripts/gpu_lock.sh` (identical copy
  of the shared script, GPU_LOCK_VERSION 2; `tests/test_gpu_lock_copy.py` checks it).
- Ollama runs on Windows and is reached from WSL only through `/mnt/c/Windows/System32/curl.exe` (humanoid's method),
  via the host-side LLM bridge (design 8.1): hold the lock, `keep_alive: 0`, `ollama.exe stop <model>` before
  releasing. NEVER change Windows `OLLAMA_HOST` or `.wslconfig` networking. Interactive calls use a short
  `GPU_LOCK_TIMEOUT` and report "GPU busy (held by X)" instead of waiting forever.
- Long CPU jobs (import, embedding, eval) run with `nice -n 19`.
- No `pkill` / `killall` / `kill -- -PGID` / pattern kills. Only `kill <PID>` for a PID I started and just verified
  (`ps -o pid,cmd -p <PID>`).

## 7. Secrets, git, workflow
- Secrets (DB password, any token) only from env vars (`.env` is git-ignored; `.env.example` has names only).
- Commit locally in small commits. Remote (later): github.com/mrsssok2/roboforge. Push only when the user asks.
- Small steps: show the plan for each stage and wait for approval before building it.
- The user is a final-year AI & DS student: when a new concept comes up, explain it in 1-3 sentences with an example.

## 8. Commands (no Python packaging / Node on the WSL host: tooling runs in containers, same versions as CI)
- stack: `docker compose up -d` (needs `.env`, see `.env.example`); UI http://127.0.0.1:3000, API
  http://127.0.0.1:8000/api/health, OpenAPI http://127.0.0.1:8000/api/docs; stop: `docker compose down` (keeps the
  DB volume; never add `-v` without asking).
- backend lint + tests (needs the `db` service up; DB tests use a separate `roboforge_test` database):
  `docker build -q --target test -t roboforge-backend-test -f backend/Dockerfile .` then
  `docker run --rm -u $(id -u):$(id -g) --network roboforge_default --env-file .env -v $PWD:/repo
  -v $HOME/projects:/projects:ro -e ROBOFORGE_PROJECTS_DIR=/projects -e PYTHONPATH=/repo/backend
  -e ROBOFORGE_CONFIG_DIR=/repo/config -w /repo roboforge-backend-test sh -c 'git config --global --add safe.directory "*";
  export TEST_DATABASE_URL="postgresql+psycopg://$POSTGRES_USER:$POSTGRES_PASSWORD@db:5432/$POSTGRES_DB";
  ruff check backend tests --config backend/pyproject.toml && python -m pytest'`. `PYTHONPATH=/repo/backend` makes the
  tests use the working tree, not the code copied into the image at build time.
- import: `ROBOFORGE_FLAGS=importer docker compose up -d`, then `curl -X POST localhost:8000/api/import -d '{}'
  -H 'content-type: application/json'`; provenance: `docker compose exec worker python -m roboforge.importer provenance`.
- frontend: `docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -v $PWD/frontend:/w -w /w node:22-bookworm-slim sh -c
  'npm ci && npm run lint && npm run typecheck && npm test && npm run build'`.
- Next.js 16.5 differs from older versions: read `frontend/node_modules/next/dist/docs/` before using a Next API.
- per-run flags: `ROBOFORGE_FLAGS=importer,dashboard docker compose up -d` (never edit `config/flags.yaml` for a run).
