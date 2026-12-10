import Link from "next/link";
import { Suspense } from "react";

import FeatureOffNotice from "@/components/FeatureOffNotice";
import ResultsTable from "@/components/ResultsTable";
import SourceLink from "@/components/SourceLink";
import SplitTag from "@/components/SplitTag";
import { apiGet, FeatureOff } from "@/lib/api";
import { SPLIT_LABEL, type RunDetail } from "@/lib/types";

async function Run({ params }: PageProps<"/runs/[id]">) {
  const { id } = await params;
  let run: RunDetail;
  try {
    run = await apiGet<RunDetail>(`/api/runs/${encodeURIComponent(id)}?limit=2000`);
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} />;
    throw e;
  }
  return (
    <>
      <p className="small">
        <Link href={`/projects/${encodeURIComponent(run.project)}?split=${run.split}`}>{run.project}</Link> ·{" "}
        <SplitTag split={run.split} reason={run.split_reason} />
      </p>
      <h1>{run.title ?? run.name}</h1>
      <div className="split-why">
        <strong>Why {SPLIT_LABEL[run.split].toLowerCase()}:</strong>{" "}
        {run.split_reason ?? "no reason recorded (imported before the split reasons existed)"}
        {run.split_source ? <span className="muted small"> · source: {run.split_source}</span> : null}
      </div>
      <p>
        Source: <SourceLink src={run.source}>{run.name}</SourceLink>{" "}
        <span className="muted">
          @ <code>{run.source.commit.slice(0, 7)}</code>
          {run.date ? ` · ${run.date} (from ${run.date_source})` : ""}
        </span>
      </p>
      {run.verdict && run.verdict_source ? (
        <p>
          Verdict as written: <SourceLink src={run.verdict_source}>{run.verdict}</SourceLink>
        </p>
      ) : null}
      {run.truncated ? (
        <p className="notice">
          {run.truncated} further numbers in this file were not stored (per-file cap); the file itself is in the source
          viewer.
        </p>
      ) : null}
      <h2>Results ({run.results.length})</h2>
      <ResultsTable results={run.results} />
    </>
  );
}

export default function Page(props: PageProps<"/runs/[id]">) {
  return (
    <main className="wide">
      <Suspense fallback={<p>Loading run…</p>}>
        <Run {...props} />
      </Suspense>
    </main>
  );
}
