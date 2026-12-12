# S5: Ask RoboForge, DEV v3 run (last DEV round) and config freeze for S7 (2026-12-12)

**DEV result: tuning evidence, not a judged result.** Held-out set (`eval/heldout/`) not opened, not run.
Follows `2026-12-12_s5_rag_dev.md` (run 1) and `2026-12-12_s5_rag_dev_v2.md` (run 2).
User decision (2026-12-12):
- build fixes 1 and 3 only;
- never build fix 2 (the server must never re-attribute citations);
- keep strict matching rules, the same as held-out;
- one run, then freeze the config whatever the result;
- no more tuning rounds before S7.

## Changes in this round
| Commit | Change |
|---|---|
| `e048ef1` | **DEV v3**, 14 new questions (11 answerable, 3 false-premise unanswerable), committed alone before the fixes. Two questions name identifiers ("lab4 v3", "Stage 1 v4a"). |
| `5680604` | **Fix 1 (RF-INC-0010):** identifiers (lab4, v4a, det_v1_s, IDs, dates) and named numbers ("Phase 4", "run 7") taken from the question need not be repeated in the cited passage. Plain numbers stay strictly checked, even when the question contains them (tested: "94 %", "7 of 8"). The scorer's hallucination re-check uses the same rule. |
| `5680604` | **Fix 3:** path/heading boost, built as a third RRF list (BM25 over path + heading), with tests. It was measured on **DEV v2** only (CPU retrieval pass, no LLM, 24 answerable questions); DEV v3 was not used for the decision. Result:<br>• off: gold in the top 8 for 20/24, MRR@30 0.615;<br>• on: 16/24, MRR@30 0.268.<br>Field weighting inside the main BM25 was also measured (not built): weight 2 gives 20/24 (0.589), weight 3 gives 20/24 (0.571).<br>**`field_boost` therefore stays off.** |
| `663c38c` | **Freeze:** `config/rag.frozen` = sha256 `b7690316…` of `config/rag.yaml`; code `5680604`, prompt ask-v3, qwen2.5:7b, k 8, gate 0.70 / 9.0, baseline 15.4, field_boost off. The runner refuses held-out mode if `rag.yaml` changes. |

Fix 2 was not built. Tests: backend 221 passed (rc 0).

## The run (1 run)
`scripts/run_rag_eval.sh dev eval/dev/rag_questions_dev_v3.jsonl`, code `5680604`, seed 1.
- Pre-checks: lock free, no Gazebo, bridge up, clean tree.
- One lock batch; wall time 114.8 s.
- Afterwards: `ollama ps` empty, lock free.
- Full output: `var/eval/dev_v3_2026-12-12/run.json` (git-ignored).
- Compact data: `docs/results/data/s5_rag_dev_v3_2026-12-12.json`.

| DEV v3 (14 new: 11 answerable, 3 not) | RAG | BM25 baseline (3 passages)* |
|---|---|---|
| Answer accuracy | **8/11** | 9/11 |
| Citation accuracy | 7/11 | 7/11 |
| Refusal correctness | 13/14 | 12/14 |
| False refusals | 1 | 1 |
| Unanswerable answered | **0/3** | 1/3 |
| Hallucination (answers given) | 0/10 | 0/11 |
| Latency: mean / median / max | 8.1 / 6.7 / 15.0 s | 0.004 s |

\* As before, the baseline "answer" is three whole passages, so its keyword check is easier to pass.

**Fix 1 observed:** E006 ("lab4 v3") and E007 ("Stage 1 v4a") produced no identifier violations. E006 still failed, for a different reason (below).

## Every RAG failure, with its root cause
| Q | Outcome | Root cause | Kind |
|---|---|---|---|
| E006 | refused by the guard after the retry | 79 % (76–82 %) is in S3/S4/S6/S8; the model cited S2, S5 twice (RF-INC-0013, same pattern as RF-INC-0011, NOT CONFIRMED why). The gold README:136 was not in the top 8. | wrong source ids (+ retrieval) |
| E011 | answered 0.223 m/s, expected 0.3 m/s | The cited `walk_s2_plan.md:71` "mean forward speed 0.223 m/s for 0.3" is a measured mean at a 0.3 command. The model called it the maximum and left out README:92 (S3), against prompt rule 4 (RF-INC-0012). The guard cannot catch this: the number is real and cited. | wrong but sourced |
| E007 | "1 fall in the 196-episode check and failed" | Content right; strict matching needs "1/196". The cited README:118 chunk is not the gold line 121. | strict matching (kept, as decided) |
| E001 | right (6.4 mm/s, force estimate) | Cited `2026-11-28_claw_run4_analysis.md`, which states it too; my gold lists only the incident | DEV gold incomplete (my error) |
| E003 | right (52 targets outside the joint limits) | Cited `2026-11-28d_claw_run7_analysis.md`; my gold lists only the incident | DEV gold incomplete (my error) |

Baseline failures:
- E014: false premise answered.
- E011: refused.
- E008: a must-include item missing.
- E006, E007: citation not gold.

## Across the three DEV runs (each 1 run, seed 1; different question sets, so NOT a trend)
| Run | Set | RAG answer acc. | Baseline answer acc. | RAG unanswerable answered | RAG hallucination |
|---|---|---|---|---|---|
| 1 (`763bbcc`, ask-v2) | v1, 21 q | 8/15 | 13/15 | 1/6 | 0/13 (after the RF-INC-0008 scorer fix) |
| 2 (`a30267b`, ask-v3) | v2, 33 q | 14/24 (new 4/9) | 20/24 (new 7/9) | 0/9 | 0/19 |
| 3 (`5680604`, frozen) | v3, 14 new q | 8/11 | 9/11 | 0/3 | 0/10 |

## What S7 will measure, and known weak points (frozen, not fixed)
- **Wrong source ids** (RF-INC-0011/0013): a correct number attached to a neighbouring source id. The guard refuses it, so the answer becomes "not found". 4 occurrences in 3 DEV runs. Not fixed, by decision: the server never re-attributes.
- **Wrong-but-sourced answers** (RF-INC-0012, run 1 D004): a real number from the wrong context. The guard checks numbers and citations, not meaning. These show only in answer accuracy.
- **Retrieval misses:** the gold passage was not in the top 8 for 4/24 on DEV v2 and E006 here. Stemming, larger k and the field boost did not help on DEV.
- **The baseline's answer accuracy** is measured on three whole passages, which is an easier test than a short answer.
- **All DEV sets were written by Claude, the builder.** My gold lists were incomplete several times (D002, D010, D030, E001, E003), which lowers citation accuracy. The held-out set was written by the independent author.

## Not run
- The held-out set (S7: 3 runs, seeds 1, 2, 3, at code `5680604` with the frozen config).
- Any second run of DEV v3.
- Fix 2 (rejected).
- Field weighting as code (only measured).
- Other models or seeds.
