# S7: Ask RoboForge on the held-out set v1, 3 runs (2026-12-12)

**This is the judged result.** The set is `eval/heldout/rag_questions_v1.jsonl`: 58 questions, 42 answerable and
16 unanswerable, written by the independent author in commit `57a0424`. **It is now SPENT** (see the end).

## Setup (measured)
- **PINS:** `sha256sum -c eval/heldout/PINS` gave `OK` before the run. The runner re-checked it, and the questions'
  sha256 is `20b27656…`.
- **Frozen config:** `config/rag.yaml` sha256 `b7690316…` = `config/rag.frozen` (freeze commit `663c38c`).
  - qwen2.5:7b, temperature 0.2, k 8, prompt ask-v3;
  - gate cosine 0.70 / BM25 9.0; baseline BM25 min 15.4; field_boost off.
- **Code:**
  - System code (retrieval, prompt, guard, scorer) = frozen `5680604`.
  - The only change before the runs was the eval harness (`d7e65c8`: `--seeds` runs all seeds in one GPU-lock batch). `git diff 5680604 d7e65c8 -- backend config scripts` touches only `rag/evalrun.py` main, its test, `scripts/run_rag_eval.sh` and `config/rag.frozen`.
- **Pre-checks:** lock free, no Gazebo, bridge up, clean tree. The GPU showed 414 MiB and 33 % use with no lock held.
- **Runs:** seeds 1, 2, 3 in **one** bridge batch (owner `roboforge:eval-heldout`), started 20:09:58Z.
  - 196 LLM calls, all ok.
  - Model loaded once (9.2 s); every later call ≤ 0.05 s load.
  - Batch wall time 1560 s; per seed 529 / 505 / 525 s.
- **Afterwards:** `ollama ps` empty, lock free.
- **Outputs:** `var/eval/s7_heldout_v1_2026-12-12/run_seed{1,2,3}.json` (git-ignored; they contain the questions).
  Their sha256 and all per-seed summaries are in `docs/results/data/s7_rag_heldout_v1_2026-12-12.json` (ids and scores only).
- **No fixes, reruns or config changes** were made after the runs.

## Results: mean and range (min–max) over 3 runs
| Metric | RAG (Ask RoboForge) | BM25 baseline (top 3 passages)* |
|---|---|---|
| Answer accuracy (42 answerable) | **0.603** (0.571–0.643; 25 / 27 / 24) | **0.738** (0.738–0.738; 31 ×3) |
| Citation accuracy (42 answerable) | 0.548 (0.524–0.571; 23 / 24 / 22) | 0.595 (0.595–0.595; 25 ×3) |
| Unanswerable answered (16) | **0.67 of 16** (0–1; 0 / 1 / 1) = 0.042 | **7 of 16** (7–7) = 0.438 |
| Numbers not in the cited sources (answers given) | 0.009 (0.000–0.026; 0/38, 0/40, 1/39)** | 0.000 (0/46 ×3)*** |
| Refusal correctness (58) | **0.925** (0.914–0.931; 54 / 54 / 53) | 0.828 (0.828–0.828; 48 ×3) |
| False refusals (answerable refused) | 3.67 (3–4) | 3 (3–3) |
| Latency per question, mean (s) | 8.88 (8.61–9.07) | 0.011 (0.009–0.012) |
| Latency per question, median (s) | 8.01 (7.66–8.53) | 0.007 (0.006–0.009) |
| Latency per question, max (s) | 36.4 (36.1–36.6) | 0.14 (0.08–0.21) |

\* The baseline's "answer" is three whole passages (about 3 × 1 k characters). Its keyword check passes whenever the
right passage is among them, so a person still has to find the answer inside it. It is deterministic, which is why its range is 0.
\** The 1 is H020, seed 3, and it **stays counted**. Root cause RF-INC-0014: the guard accepts a source number rounded
half-up to the answer's precision (by design); the scorer requires the exact token. The answer's number rounds a
cited number, but the scorer's rule counts it. For RAG, this metric re-checks the guard with the same tokenizer; it is not an independent judge.
\*** The baseline copies passages verbatim, so this is 0 by construction.
RAG latency is with the model already loaded (batch). An interactive cold call adds the model load: 34 s measured once in S5.

**Reading:**
- RAG answers fewer held-out questions correctly than the keyword baseline: 0.603 vs 0.738, and the ranges do not overlap.
- RAG is better at refusing: it answered 0–1 of 16 unanswerable questions, against 7 for the baseline (refusal correctness 0.925 vs 0.828).
- Citations: 0.548 vs 0.595, ranges not overlapping.
- The DEV runs pointed the same way: RAG trailed the baseline on answers and beat it on refusals.

## RAG failures
26 of the 58 questions failed in at least one run: 23 in all three runs, 3 in one or two. Failure instances over the 3 runs, by type, taken from the runner's own fields:

| Instances | Type | Questions (seeds) |
|---|---|---|
| 39 | answered, but a required fact and/or number is missing (24 fact, 9 number, 6 both) | H001, H005, H006 (s2, s3), H007, H012, H015, H020 (s1, s3), H031, H032, H034, H040, H042, H045 (s1, s3), H049 |
| 22 | answer passes the check, but no cited source is a gold source | H010, H013, H017, H023, H026, H027, H045 (s2), H046 |
| 8 | refused by the guard: the number is in ANOTHER retrieved source than the one cited (pattern RF-INC-0011, NOT CONFIRMED why) | H041 (all 3), H055 (all 3), H022 (s3), H036 (s3) |
| 3 | refused by the guard: the number is in none of the retrieved sources | H006 (s1), H020 (s2), H036 (s1) |
| 2 | unanswerable question answered | H047 (s2, s3) |
| 1 | number not in the cited sources | H020 (s3): RF-INC-0014 (scorer/guard rounding rule mismatch, confirmed) |

**Root causes per question: NOT DONE.**
- To tell, for example, a wrong answer from a correct paraphrase, or a retrieval miss from a model miss, I have to read each failed question, its gold sources and the answer.
- When I tried to read the now-spent set after the 3 runs, the action was denied by the permission classifier (rule: Claude never opens `eval/heldout/`). I did not work around it.
- Only the two root causes visible without question text are confirmed:
  - **RF-INC-0014:** the H020 number, mechanically checked.
  - **Wrong-source-id refusals (8 instances):** the guard's own messages show the number was in another retrieved source.

Everything else in the table is a **category, not a root cause**. Per-question root causes need your permission to read the spent set (or its run outputs) for the analysis.

## What was NOT done
- **Per-question root-cause analysis** (blocked, above).
- **Any fix, rerun or config change after the runs** (by decision).
- **An independent hallucination judge:** the metric uses the guard's tokenizer.
- **Meaning check:** wrong-but-sourced answers show up only in answer accuracy.
- **Other models, seeds or temperatures.**

## Held-out v1 is SPENT
`eval/heldout/rag_questions_v1.jsonl` was used for this judgement on 2026-12-12. From now on:
- **Regression only:** it may show that a later change did not break what worked here.
- **No new claims:** it can never support a new claim or judge a fix.
- **A new claim needs `rag_questions_v2.jsonl`** from the independent author, committed alone before the code it judges runs on it.

This is marked in `docs/design.md` (section 10) and `docs/rag_heldout_format.md` ("Status of the sets").
