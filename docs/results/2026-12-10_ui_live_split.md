# UI + live update + split fix (user request 2026-12-10, before S5; CPU only)

Commits: c828939, 3d66041, 49c99c1 (split fix), 095579a (live backend), 6556310 (dark UI), plus the commit adding
this report. Tests: backend 128 passed, frontend 51 passed (lint + typecheck + build clean). Every new feature is
behind a default-off flag (`split_refs`, `auto_import`, `activity_feed`, `dashboard_charts`); this run used
`ROBOFORGE_FLAGS=importer,dashboard,embeddings,incident_explorer,whatif_lab,split_refs,auto_import,activity_feed,dashboard_charts`.

## 1. Split labelling fix (flag `split_refs`)

How the projects mark the split in COMMITTED files (nothing guessed; no held-out suite file opened):
- the run's own filename / title / section headings (old rule, kept);
- a document preamble that scopes the whole file to one split, e.g. "DEV only", "All numbers below are on the
  held-out test split", "The DEV suite below" (exact phrases only; ambiguous mentions such as "blind RL policy",
  "held by gurdy4:rl_dev_run", "not yet evaluated: the held-out ..." do not count - each is a test);
- a markdown link to the run from a README / report row or section, e.g. README.md section "RL (MuJoCo / MJX), DEV";
  the row's own words win over its heading;
- humanoid2 inherits the split of runs it copied from humanoid.

Runs by split, before (S1 import) -> after (import job 49):

| project   | before                                  | after                                   |
|-----------|-----------------------------------------|-----------------------------------------|
| gurdy2    | heldout 2, unknown 48                   | heldout 3, unknown 47                   |
| gurdy3    | dev 12, heldout 34, mixed 6, unknown 218| dev 13, heldout 35, mixed 6, unknown 216|
| gurdy4    | dev 8, heldout 13, mixed 7, unknown 14  | dev 8, heldout 14, mixed 7, unknown 13  |
| humanoid  | unknown 43                              | dev 9, unknown 34                       |
| humanoid2 | unknown 52                              | dev 9, unknown 43                       |

22 runs changed (known-split runs 82 -> 104; new sources: link 12, preamble 5, inherited 5). Every run now stores `split_source` (filename | title | heading | preamble | link | inherited | none)
and `split_reason`; the run page shows "Why <split>: ...". Unknown runs carry one of two reasons:
"linked, but no split label" (gurdy2 47, gurdy3 216, humanoid 14, humanoid2 13) or
"no split stated in the filename, title or section headings" (gurdy4 13, humanoid 20, humanoid2 30).

Point to check: gurdy4 touchdown_margin became held-out from README.md:173, a comparison row
"in every held-out v5 run"; the wording supports it but it is a comparison line, not a run report.

Open decision (NOT applied): gurdy2 says "test split / test set ... held out" (phase5_design.md:437). Mapping
"test split" to held-out would move more gurdy2 runs; that needs your decision.

humanoid2 S6 practice runs: NOT committed. No committed path contains "practice" or "s6"; output goes to the
git-ignored `rl_runs/live/s6/practice_*` (docs/walk_policy_thresholds.yaml:266). Only README.md:201 and the
incident INC-0093 describe them. So the "practice" count is 0 for every project.

## 2. Look (dark theme)

- Sidebar: RoboForge, Projects / Incidents / What-if Lab / Ask ("S5, not built", not a link); active page
  highlighted (accent bar); becomes a top bar under 820 px.
- Colors: one accent (#6aabf1), links #84b9f3. `theme.test.ts` checks every text token on every surface and every
  split tag against WCAG >= 4.5:1; lowest measured pair: --ok on --surface-2 = 6.19:1.
- Split tags: held-out / dev / practice / mixed / unknown, each colored AND carrying the word; unknown is dashed.
- Summary cards (measured, `/api/overview`): 27,547 results; 333 own incidents; 52 held-out runs and 39 dev runs of
  457 (mixed 13, unknown 353, practice 0).
- Charts: incidents per week x project, results per week x project (week of the run date; 0 undated results, 0
  undated incidents), held-out pass counts. Palette = dataviz reference dark slots 1-5, fixed per project;
  legend, per-segment tooltip, table view.
- Held-out pass rates: only real numbers. Only gurdy4 writes machine-readable held-out verdicts ("a / b PASS"):
  claw v2 3/3, v3 2/3, v4 3/3, claw v2 regression 3/3, v6 3/3, each linked to its line (e.g.
  2026-11-29b_claw_dev_and_heldout_v3.md:13). Other projects show none; the chart says so.
- Wider layout (max 1440 px), base font 17 px; tables scroll instead of overflowing (fixes the /incidents overflow).

## 3. Live (still read-only)

- auto_import: the worker compares `git rev-parse <default branch>` with the imported commit every 300 s and
  queues an import (trigger "auto") only for changed projects with nothing queued/running. On this stack every
  HEAD equals the imported commit, so nothing was queued (correct). A NEW commit was NOT observed live (I make no
  commits in the projects); it is tested on throwaway repos (`test_auto_import_queues_only_changed_projects`).
- Import granularity is per project: a changed project is re-imported whole (0.6 s for gurdy4, job 55) and then its
  text is re-embedded (~2 min CPU for gurdy4, job 56). Not per file.
- Activity feed: per import, the delta vs the previous import (results / own incidents / runs) and numbers checked by
  the provenance step. Job 55 (forced gurdy4 re-import at the same commit): "no change", 838 / 838 numbers checked,
  0 misses. Imports from before this feature say "change ... not recorded" instead of claiming "no change".
- Live progress: phase, files done / total, numbers checked, written on a separate DB connection while the import
  runs; the page polls every 2 s while a job runs. Final state of job 55: 68 / 68 files, 838 numbers. The gurdy4
  import was faster than my 1.5 s sampling, so only the "reading tree" phase was caught live; a progress bar
  mid-import was NOT captured in a screenshot.
- "last updated X min ago" is in the sidebar on every page (via `/api/status`, refreshed every 30 s).

## Screenshots (headless Chrome in a container, `docs/results/screens/2026-12-10/`)

before/: home, humanoid, incidents, whatif (1440 px), home_phone (390 px).
after/: the same five plus incidents_phone, run_dev, run_unknown, run_unknown_phone.

Seen in the screenshots and NOT fixed / NOT verified:
- On the project and run pages the "last updated" line is missing in the screenshot although `--dump-dom` of the
  same page contains "last updated 7 min ago · auto-import on". Likely cause: on dynamic routes the sidebar first
  renders as the Suspense fallback and is then replaced, so its client fetch starts again. NOT confirmed in a real
  browser.
- At 390 px the chart axis labels are small (the SVG scales down); the table view has the same numbers.
- The What-if Lab's split column still prints plain text, not the colored tag.

## Resources

Memory at rest after the run (`docker stats`): worker 526 MiB / 1 GiB, api 260 MiB, db 253 MiB, web 53 MiB. CPU
only; no GPU or Ollama used. Incident groups rebuilt at 0.90 (unvalidated): 48 groups, 119 of 333 incidents.
What-if runs that pointed at re-imported runs keep their snapshot; their run link is NULL.
