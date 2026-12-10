# S2 dashboard report (2026-12-10)

## What works (measured on the running stack, data = the S1 import of the five default-branch HEADs)
- Read API behind flag `dashboard` (409 when off: checked on the real stack, and the home page then shows the
  "feature flag `dashboard` is off" notice with no data).
- Pages, server-rendered per request inside `<Suspense>` (curl gets the rendered tables):
  `/` projects overview (runs per split, results, incidents own/all, coverage), `/projects/[name]` runs in separate
  Dev / Held-out / Practice / Mixed / Unknown tabs (gurdy4: 8 / 13 / 0 / 7 / 14; the held-out tab lists 13 runs, all
  `data-split="heldout"`), `/runs/[id]` results grouped by their own split, `/source/...` committed text with line
  anchors (CSS `:target` highlight).
- Provenance in the browser HTML: 40 random run pages (seed 7) had 1626 number cells; **1626 / 1626** are links to a
  `/source/...#L<n>` line. 60 of those links (random) were followed: **60 / 60** source pages show the value on the
  linked line.
- Held-out data file (e.g. `gurdy3/docs/results/data/vla_heldout_v1/brief.txt`): the source page shows only
  "held-out data folder: listed by path + size only, contents never read (decision D1)" and no text.

## Tests
- Backend: 66 passed (4 new S2 API tests: flag gate on every route; every result / verdict source points at an
  existing line of the stored file at its commit; held-out data and listed files return metadata only; denied -> 404).
- Frontend: 8 passed (5 new: every number cell inside a source link, no digit outside a link; results grouped by
  split; split tabs + runs table never mix splits). Lint, `next typegen && tsc`, `next build` OK.

## Memory (docker stats, idle after the page checks)
web 56 MiB, api 75 MiB, db 197 MiB, worker 51 MiB.

## NOT done / limits
- Not opened in a real browser (no browser here); checks are on the HTML the server sends.
- Values are shown exactly as written in the source (`value_text`); multi-number cells show `[1] [2]` names (S1 limit).
- No charts (incident timeline is S3), no cross-project search, no auth (ports bound to 127.0.0.1 only).
- Run pages list at most 2000 results; project tabs at most 500 runs (largest tab today: gurdy3 unknown, 218).
- CI on GitHub has not run (no remote).
