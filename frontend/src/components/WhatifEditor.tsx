"use client";

import { useState } from "react";

import WhatifBanner from "./WhatifBanner";
import WhatifItems from "./WhatifItems";
import { WHATIF_LABEL, type WhatifOutput } from "@/lib/types";

/** Edited text per threshold -> only the values that differ from the original, parsed as JSON. */
export function changedThresholds(
  thresholds: WhatifOutput["thresholds"],
  edits: Record<string, string>,
): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, text] of Object.entries(edits)) {
    let v: unknown;
    try {
      v = JSON.parse(text);
    } catch {
      throw new Error(`${k}: not a number / list / true-false (${text})`);
    }
    if (JSON.stringify(v) !== JSON.stringify(thresholds[k]?.original)) out[k] = v;
  }
  return out;
}

export default function WhatifEditor({ baseline }: { baseline: WhatifOutput }) {
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [result, setResult] = useState<WhatifOutput | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function rescore() {
    setError(null);
    let thresholds: Record<string, unknown>;
    try {
      thresholds = changedThresholds(baseline.thresholds, edits);
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    setBusy(true);
    try {
      const r = await fetch("/api/whatif", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          adapter: baseline.adapter,
          run_id: baseline.run.id,
          thresholds,
        }),
      });
      const body = await r.json();
      if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
      setResult(body as WhatifOutput);
    } catch (e) {
      setResult(null);
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const label = (k: string) => (baseline.adapter === "A1" ? (baseline.items.find((i) => i.key === k)?.name ?? k) : k);

  return (
    <section>
      <WhatifBanner />
      <h2>Thresholds</h2>
      <p className="muted small">
        Values as JSON (number, [low, high], true/false). Thresholds no rule uses are shown but cannot change anything.
      </p>
      <div className="threshold-grid">
        {Object.entries(baseline.thresholds).map(([k, t]) => (
          <label key={k}>
            <span>
              {label(k)}
              {baseline.adapter === "A1" ? <span className="muted small"> (row {k})</span> : null}
            </span>
            <input
              aria-label={k}
              disabled={!t.used}
              defaultValue={JSON.stringify(t.original)}
              onChange={(e) => setEdits({ ...edits, [k]: e.target.value })}
            />
          </label>
        ))}
      </div>
      <button type="button" onClick={rescore} disabled={busy}>
        {busy ? "re-scoring…" : "Re-score (what-if)"}
      </button>
      {error ? (
        <p className="notice bad" role="alert">
          {error}
        </p>
      ) : null}
      {result ? (
        <div className="whatif-result">
          <h2>
            What-if #{result.id}: verdict {result.verdict.original ?? "–"} →{" "}
            {result.verdict.rescored ?? "not re-scorable"} <span className="muted small">({WHATIF_LABEL})</span>
          </h2>
          <p className="small">
            Export: <a href={`/api/whatif/${result.id}/export.csv`}>CSV</a> ·{" "}
            <a href={`/api/whatif/${result.id}/export.json`}>JSON</a>
          </p>
          <WhatifItems items={result.items} />
        </div>
      ) : null}
    </section>
  );
}
