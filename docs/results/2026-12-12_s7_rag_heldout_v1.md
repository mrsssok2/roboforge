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

## RAG failures: per-question root causes
Added 2026-12-12 after the user's permission to read the spent set. Sources: the questions and gold sources in
`eval/heldout/rag_questions_v1.jsonl`, and the runner outputs `run_seed{1,2,3}.json`; the analysis dump is
`var/eval/s7_failures.txt` (git-ignored). **No system change and no rerun:** the numbers above stay as measured.

**Correction to the first version of this report:**
- That version listed 8 "refused: wrong source id" and 3 "refused: number in none of the sources", taken from the guard's messages alone.
- With the question text visible, 7 of those 11 are a different, confirmed bug (RF-INC-0015, below).
- Corrected split of the 11 refusals: RF-INC-0015 7, real wrong source id (RF-INC-0011 pattern) 3, a genuinely invented number blocked 1.

26 of the 58 questions failed in at least one run.

### By root cause
| Root cause | Questions (seeds) | Failure instances | Incident |
|---|---|---|---|
| **Guard bug:** a source label written inside the sentence ("(S6)", "[S3, S7]") is checked as an identifier, so the sentence is refused. 6 of the 7 answers had the right content. | H055 (1, 2, 3), H036 (1, 3), H022 (3), H020 (2) | 7 | **RF-INC-0015 (new)** |
| **Wrong source id:** correct number, neighbouring source cited; the retry hint was not followed | H041 (1, 2, 3) | 3 | RF-INC-0011 |
| **Retrieval miss:** gold passage not in the top 8, so the answer was built from other passages (wrong, outdated or partial) | H001, H005, H006, H020, H042 (1, 2, 3 each) | 15 | none (category; see "What this shows") |
| **Cross-project retrieval:** no per-project share in the top 8 | H031 (1, 2, 3: 8/8 sources gurdy4), H040 (1, 2, 3: gold gurdy3 passage not retrieved) | 6 | **RF-INC-0016 (new)** |
| **Differing values in the sources:** the model gave one value, not the one asked for, and not both (prompt rule 4 not followed) | H007 (77/90 vs 52/90 given, 85/90 vs 57/90 expected), H015 (28/32 given, 26/32 expected), H034 (10.4 % → 80.0 % given, 16.9 % → 80 % expected) | 9 | RF-INC-0012 (same pattern) |
| **Incomplete answer:** gold retrieved, but the essential item was left out | H032 (mechanism, no 11.2 mm), H049 (touchdown speeds, not the 0.4 m/s clamp cause), H045 (1, 3: det_v32_s.onnx not named) | 8 | none |
| **Correct answer; the cited passage states it but is not in the gold list** (gold list incomplete or line range narrow) | H010, H013, H017, H023, H026, H027, H046 (1, 2, 3 each), H045 (2) | 22 | none (scoring as specified) |
| **Strict matching:** the concept is explained without the required term | H012 ("goal role" not used, mechanism described) | 3 | none (strict rules kept) |
| **False premise answered:** "Unitree's own model" (simulation) read as real G1 hardware | H047 (2, 3) | 2 | **RF-INC-0018 (new)** |
| **Rounding coincidence:** the guard accepted "8" because an unrelated "8.2" was cited; the scorer counted it | H020 (3) | 1 | RF-INC-0014, **RF-INC-0017 (new)** |
| **Invented number caught by the guard** (correct behaviour, scored as a false refusal) | H006 (1): "27/27" in no source | 1 | none |

Some runs fail for two reasons at once (e.g. H020 s3: retrieval miss + rounding coincidence), so the row counts add up to more than the number of failed runs.

### Per failed question
| Q | Question (short) | Seeds failed | What happened | Root cause |
|---|---|---|---|---|
| H001 | why det_v33_s not adopted (gurdy3) | 1, 2, 3 | answered from another part of the same file (76.3 % far-set numbers); 0.761 missing | retrieval miss (gold line 13 not in top 8) |
| H005 | why the first claw mission in Gazebo failed (gurdy4) | 1, 2, 3 | answered "box 34.5 mm off" from CLAUDE.md; knee / 0.61 N.m missing | retrieval miss (none of the 5 gold files in top 8) |
| H006 | gurdy2 final eval: passed after re-runs | 1, 2, 3 | s1: model invented "27/27", guard blocked; s2, s3: misread a "27 / 0" row (it is in the source) | retrieval miss (gold lines not retrieved) + misreading |
| H007 | gurdy4 grasp VLA vs scripted | 1, 2, 3 | gave 77/90 vs 52/90 (another result in the sources), not 85/90 vs 57/90 | differing values (RF-INC-0012) |
| H010 | gurdy4 flight payload limit | 1, 2, 3 | 100 g correct; cited design.md:284-305, gold design.md line 29 | correct; citation outside the gold lines |
| H012 | cause of the false claim, gurdy3 blind VLN v2 | 1, 2, 3 | mechanism explained (validator did not check which thing is the goal); term "goal role" absent | strict matching |
| H013 | humanoid2 settle time with arms moving | 1, 2, 3 | 7.5 s correct; cited incident line 84, gold lists line 81 | correct; gold list incomplete |
| H015 | humanoid qwen2.5:7b benign set | 1, 2, 3 | gave 28/32 from docs/brain.md (gold file), expected 26/32 (incident 44) | differing values (RF-INC-0012) |
| H017 | gurdy2 selected walking policy | 1, 2, 3 | terrain_dr2 correct; cited CLAUDE.md | correct; gold list incomplete |
| H020 | cause of the Nav2 "path blocked" failures in lab4 (gurdy3) | 1, 2, 3 | other causes from the same file (ack timeouts, free poses); default_server_timeout missing; s2 label bug; s3 "8" via the rounding coincidence | retrieval miss + RF-INC-0015 (s2) + RF-INC-0017 (s3) |
| H022 | why humanoid2's w1 reward stood still | 3 | right content, refused on "(S6)" | RF-INC-0015 |
| H023 | gurdy4 idle creep fix | 1, 2, 3 | backward Euler correct; cited CLAUDE.md | correct; gold list incomplete |
| H026 | gurdy3 rc=126 | 1, 2, 3 | exec bit correct; cited the overnight reports, not the incident (which was retrieved) | correct; gold list incomplete |
| H027 | gurdy2 flat_bc_v1 cost of transport | 1, 2, 3 | 18.3 vs 7.35 correct; cited phase2_flat.md:86-101, gold lines 70-73 | correct; citation outside the gold lines |
| H031 | local LLM planners of gurdy3 and gurdy4 | 1, 2, 3 | only gurdy4 (qwen3:1.7b); 8/8 sources gurdy4 | RF-INC-0016 |
| H032 | why one gurdy4 claw v5 try lost the box | 1, 2, 3 | re-centre mechanism right; 11.2 mm missing (gold retrieved) | incomplete answer |
| H034 | det_v32_s coloured mini-cone recall gain | 1, 2, 3 | gave 10.4 % → 80.0 % (RESULTS.md); expected 16.9 % → 80 % (overnight_1128, retrieved) | differing values (RF-INC-0012) |
| H036 | humanoid second Gazebo teach run 7/8 | 1, 3 | right content (clip 2.7 s), refused on "S3" in the text; s2 passed | RF-INC-0015 |
| H040 | projects with a coupled gripper | 1, 2, 3 | only gurdy4; gold gurdy3 passage not in top 8 (6 other gurdy3 passages were) | RF-INC-0016 / retrieval miss |
| H041 | why gurdy4 slid sideways on camera landings | 1, 2, 3 | 2.68 mm (in S1, the gold) cited as S2; retry failed | wrong source id (RF-INC-0011) |
| H042 | did learned RL replace the gurdy4 crawl | 1, 2, 3 | older status ("not a usable learned gait yet", v4); gentle25 (v7) missing | retrieval miss (outdated answer) |
| H045 | why the gurdy3 needed-scans fetch test was invalid | 1, 3 | detector died at launch, filename missing; s2 complete but cited incident 94 (not in gold) | incomplete answer; gold list incomplete |
| H046 | gurdy3 first blind VLN score | 1, 2, 3 | 14/22 correct; cited CLAUDE.md | correct; gold list incomplete |
| H047 | (unanswerable) humanoid2 on real G1 hardware | 2, 3 | answered "0 falls" from "Unitree's own model" | RF-INC-0018 |
| H049 | why gurdy4 touchdowns were near 0.3 m/s | 1, 2, 3 | gave the touchdown speeds, not the cause (clamp, 0.4 m/s); gold retrieved but not used | incomplete answer |
| H055 | humanoid2 selected policy run and steps | 1, 2, 3 | right content (run 3, 47.3 M), refused on "[S3, S7]" | RF-INC-0015 |

### What this shows (no fix made; for a future stage with a new held-out set)
- **The largest single bug is in my server code, not the model:** RF-INC-0015 refused 6 correct answers over the 3 runs.
  Any estimate of its effect on the scores is not measured and is not given here.
- **Retrieval is the largest model-independent loss:** 5 questions had no gold passage in the top 8 (H001, H005, H006,
  H020, H042). For the cross-project H031 and H040 the gurdy3 half was not retrieved.
- **The guard did what it can:**
  - it blocked one invented number (H006 s1);
  - it cannot catch real numbers used in the wrong context (H007, H015, H034, H047);
  - its rounding rule let one coincidental integer through (RF-INC-0017).
- **About a third of the failure instances (22 + 3) are correct content judged by strict, as-specified scoring.** These
  stay failures, as decided.

## What was NOT done
- **Any fix, rerun or config change after the runs** (by decision).
- **An independent hallucination judge:** the metric uses the guard's tokenizer.
- **Meaning check:** wrong-but-sourced answers show up only in answer accuracy.
- **Other models, seeds or temperatures.**
- **An estimate of what the scores would be without RF-INC-0015** (not measured; a fix would need a new held-out set to judge it).

## Held-out v1 is SPENT
`eval/heldout/rag_questions_v1.jsonl` was used for this judgement on 2026-12-12. From now on:
- **Regression only:** it may show that a later change did not break what worked here.
- **No new claims:** it can never support a new claim or judge a fix.
- **A new claim needs `rag_questions_v2.jsonl`** from the independent author, committed alone before the code it judges runs on it.

This is marked in `docs/design.md` (section 10) and `docs/rag_heldout_format.md` ("Status of the sets").
