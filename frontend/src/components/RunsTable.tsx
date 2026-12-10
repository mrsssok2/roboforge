import Link from "next/link";

import SourceLink from "@/components/SourceLink";
import SplitTag from "@/components/SplitTag";
import { SPLIT_LABEL, SPLITS, type RunSummary, type Split } from "@/lib/types";

/** Split tabs + the runs of ONE split. Runs of other splits are dropped even if passed in (never mixed). */
export function SplitTabs({
  project,
  counts,
  active,
}: {
  project: string;
  counts: Record<Split, number>;
  active: Split;
}) {
  return (
    <nav className="tabs" aria-label="splits">
      {SPLITS.map((s) => (
        <Link
          key={s}
          href={`/projects/${encodeURIComponent(project)}?split=${s}`}
          className={s === active ? "tab active" : "tab"}
          aria-current={s === active ? "page" : undefined}
        >
          <SplitTag split={s} /> {counts[s] ?? 0}
        </Link>
      ))}
    </nav>
  );
}

export default function RunsTable({ runs, split }: { runs: RunSummary[]; split: Split }) {
  const shown = runs.filter((r) => r.split === split);
  if (!shown.length) return <p className="muted">No {SPLIT_LABEL[split]} runs.</p>;
  return (
    <table className="runs" data-split={split}>
      <thead>
        <tr>
          <th>date</th>
          <th>run (source file)</th>
          <th>verdict</th>
          <th>results</th>
        </tr>
      </thead>
      <tbody>
        {shown.map((r) => (
          <tr key={r.id} data-split={r.split}>
            <td title={r.date_source ? `date from ${r.date_source}` : undefined}>{r.date ?? "–"}</td>
            <td>
              <Link href={`/runs/${r.id}`}>{r.title ?? r.name}</Link>
              <div className="muted small">{r.name}</div>
              {r.split === "unknown" && r.split_reason ? (
                <div className="muted small">why unknown: {r.split_reason}</div>
              ) : null}
            </td>
            <td>
              {r.verdict && r.verdict_source ? (
                <SourceLink src={r.verdict_source}>{r.verdict}</SourceLink>
              ) : (
                <span className="muted">–</span>
              )}
            </td>
            <td className="num">
              {r.n_results}
              {r.truncated ? <span className="muted"> (+{r.truncated} not stored)</span> : null}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
