# Post-S7 fixes RF-INC-0015 and RF-INC-0017: DEV run (2026-12-18)

> **DEV, after S7, not a held-out claim.** These numbers come from the DEV sets that were used for tuning in S5.
> The spent held-out v1 set was **not** re-run or re-scored. Any claim that the fixes help on unseen questions
> needs a new held-out v2 set from the independent author.

## What changed (commits)
- `6f3eda5` **RF-INC-0015:** `assemble()` drops source labels the model writes inside the text, such as "(S6)",
  "[S3, S7]" or "(sources S1, S2)". They are never turned into citations; only the reply's `sources` field cites,
  so there is no re-attribution. Text like "(S1 run)" or "room S2B" stays.
- `731c935` **RF-INC-0017:** guard rounding. An integer in an answer must equal a source value (12 <- 12.0); it no
  longer passes because an unrelated cited number rounds to it (8 <- 8.2). Rounding is still accepted at one decimal
  or more (0.63 <- 0.625).
- Tests were written first. On the old code they failed: 7 label cases and 3 integer cases. All backend tests pass
  after the fixes.
- Config is unchanged (`config/rag.yaml`, same as the S7 freeze): qwen2.5:7b, temperature 0.2, seed 1, k 8,
  prompt ask-v3.

## Run
- One run per DEV set, each one GPU-lock batch on the host bridge. Before the runs: lock free, no Gazebo, clean
  tree, code at `731c935`. The commit `906e345` that added the demo scripts landed during the v1 run; it touches only `scripts/demo/`.
- Outputs: `var/eval/dev{,_v2,_v3}_postS7_2026-12-18/run.json` (git-ignored). Summaries and sha256 are in
  `docs/results/data/dev_postS7_fixes_2026-12-18.json`.

| set | RAG answer | baseline answer | RAG citation | baseline citation | RAG refusal correct | baseline refusal correct | RAG unanswerable answered | baseline unanswerable answered | RAG numbers not in sources | RAG median latency (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| DEV v1 (21 q) | 12/15 | 13/15 | 10/15 | 9/15 | 21/21 | 17/21 | 0 | 3 | 0/15 | 6.33 |
| DEV v2 (33 q) | 16/24 | 20/24 | 15/24 | 18/24 | 30/33 | 29/33 | 0 | 3 | 0/21 | 7.23 |
| DEV v3 (14 q) | 8/11 | 9/11 | 7/11 | 7/11 | 13/14 | 12/14 | 0 | 1 | 0/10 | 7.04 |

## What this does and does not show
- **DEV v3 is the only like-for-like comparison.** Its previous run (2026-12-12) used the same frozen code minus
  the two fixes. The result is identical: RAG 8/11 answers, 7/11 citations, 13/14 refusals; the same single guard
  refusal (E006).
- **DEV v1 and v2 were last run on older code:** before prompt ask-v3 (v1) and before fix 1 (v2). Their changes
  since then mix every S5 change with these two fixes, so they are **not** attributed to RF-INC-0015/0017.
- **No DEV question triggered either bug,** before or after: no guard refusal in any DEV run was on an "S#" label,
  and no new refusal came from the integer rule. So DEV does not measure the fixes' effect. The unit tests do, and
  the held-out effect is **not measured**.
- The baseline is deterministic and unchanged by these fixes. Its DEV numbers equal the earlier runs.
