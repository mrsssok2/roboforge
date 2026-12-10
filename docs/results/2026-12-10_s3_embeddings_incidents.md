# S3 report: CPU embeddings + incident explorer (2026-12-10)

Commits: 86869fa (chunks, embeddings, incident API), b9c9502 (fix RF-INC-0002), 149baf1 (pages), this report.
Flags used for the checks: `ROBOFORGE_FLAGS=importer,dashboard,embeddings,incident_explorer[,whatif_lab]` (all
default OFF in config/flags.yaml). No GPU, no Ollama, no gpu_lock (lock was free; load avg 0.9-5.7 during the job).

## What works (measured)
| item | number | source |
|---|---|---|
| chunks embedded (job 36) | 4119: gurdy2 620, gurdy3 2123, gurdy4 663, humanoid 474, humanoid2 239 | `GET /api/import/jobs` job 36 counts |
| incident chunks (own records only) | 333 = 115 + 125 + 71 + 22 (humanoid2's 71 inherited copies not embedded again) | same |
| embedding time | 894 s for 4119 chunks (~4.6 chunks/s), 4 ONNX threads, nice 19, batch 8 | job 36 `seconds_embed` |
| inputs longer than 2000 chars | 100 (the model reads only the first 512 tokens of these; full text stays searchable) | job 36 `long_inputs_over_2000_chars` |
| peak memory during embedding (74 samples, 10 s apart) | worker 717.5 MiB / 1 GiB, db 285.4 MiB, api 81.8 MiB, web 55.6 MiB | docker stats |
| idle memory, all S1-S4 flags on | worker 52 MiB, web 64.7 MiB, api 144.7 MiB, db 222.3 MiB | docker stats after restart |
| incident API (curl) | list 333 own / 404 with inherited; timeline sums to 333 (0 undated); search, detail, similar, groups 200 | curl, this run |
| pages (curl HTML) | /incidents (chart, legend, table view), /incidents/583 (6 source line links, similar list), /incidents/groups: 200 | curl |
| tests | backend 82 -> 112 at end of S4; frontend 14 (S3) | pytest / vitest |

**Similar incidents, by-hand check** (my judgement, NOT a metric; 10 incidents drawn with `random.seed(7)`):
the top-1 neighbour is the same failure family for 6 / 10 (e.g. "machine froze overnight" -> "laptop powered
off during overnight run"; spoken-altitude parsing cases group together; white cones -> "every cone named white").
4 / 10 have only loosely related neighbours (VLM landing veto, Nav2 abort, eval-timing bug, retarget test). The
model matches wording and setting, not causes: the page says "similar wording, not a proven common cause".

**Groups**: average-linkage on cosine, threshold 0.90 (UNVALIDATED; kept by user decision 2026-12-10, labelled "unvalidated" in the UI), chosen just above the median nearest-neighbour similarity
(0.892; percentiles p5 0.828, p50 0.892, p95 0.944; median of all pairs 0.745) because bge-small similarities are
compressed. NOT validated (no labelled data). Result: 48 groups covering 119 / 333 incidents, sizes 10, 8, 4, 4,
3 x5, 2 x39; only 2 groups span two projects.

**Timeline chart**: categorical slots 1-5 of the dataviz reference palette, one fixed slot per project; validator:
light ALL PASS (contrast WARN for 4 slots below 3:1 -> relieved by legend + table view), dark ALL PASS.

## Incidents found
- RF-INC-0002: first embed job (35) thrashed at the worker's 1 GiB limit (538 MB swap, ~1 chunk/s) with batch 32;
  a restarted worker left the job `running` forever. Fix b9c9502: batch 8 (env `ROBOFORGE_EMBED_BATCH`), orphaned
  running jobs marked failed at worker start. Confirmed by job 36 (peak 717.5 MiB, 0 swap, done).
- RF-INC-0003: my RF-INC-0002 record had `logs` as a string (caught by tests/test_incidents_log.py); corrected by
  a new record, not by rewriting.

## NOT done / NOT verified
- Pages checked with curl only, not in a real browser; the chart's look (label collisions, dark mode) was not
  eyeballed (dataviz step 7 not done). Hover tooltip covered by component tests only.
- HNSW recall vs exact search not measured (333 incident vectors: exact would also be fast).
- Group threshold unvalidated; similar-incident quality only judged by me on 10 cases.
- Text past 512 tokens of a chunk is not in its vector (100 chunks affected).
- Other data files (logs, csv, txt, tries.jsonl) are not chunked (design S3); S5 may add them.
- CI not run (no remote yet).
