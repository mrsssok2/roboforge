import Link from "next/link";
import { Suspense } from "react";

import FeatureOffNotice from "@/components/FeatureOffNotice";
import IncidentTable, { StatusBadge } from "@/components/IncidentTable";
import SourceLink from "@/components/SourceLink";
import { apiGet, FeatureOff } from "@/lib/api";
import type { IncidentDetail, SimilarList } from "@/lib/types";

async function Similar({ id }: { id: string }) {
  let sim: SimilarList;
  try {
    sim = await apiGet<SimilarList>(`/api/incidents/${id}/similar?k=5`);
  } catch (e) {
    return <p className="muted">Similar incidents unavailable: {(e as Error).message}</p>;
  }
  return (
    <>
      <p className="muted small">
        Nearest by cosine similarity of CPU embeddings ({sim.model}), across all projects. Similar wording, not a
        proven common cause.
      </p>
      <IncidentTable items={sim.items} />
    </>
  );
}

async function Detail({ params }: PageProps<"/incidents/[id]">) {
  const { id } = await params;
  let d: IncidentDetail;
  try {
    d = await apiGet<IncidentDetail>(`/api/incidents/${encodeURIComponent(id)}`);
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} flag="incident_explorer" />;
    throw e;
  }
  return (
    <>
      <h1>
        {d.ext_id} <span className="muted">· {d.project}</span>
      </h1>
      <dl className="facts">
        <dt>date</dt>
        <dd>{d.date ?? d.date_raw ?? "–"}</dd>
        <dt>robot / env</dt>
        <dd>
          {d.robot ?? "–"} / {d.env ?? "–"}
        </dd>
        <dt>symptom</dt>
        <dd>{d.symptom}</dd>
        <dt>root cause</dt>
        <dd>
          <StatusBadge status={d.root_cause_status} /> {d.root_cause}
        </dd>
        <dt>fix commits</dt>
        <dd>{d.fix_commits.length ? d.fix_commits.map((c) => <code key={c}>{c} </code>) : "–"}</dd>
        <dt>test added</dt>
        <dd>{d.test_added ?? "–"}</dd>
        <dt>source</dt>
        <dd>
          <SourceLink src={d.source}>{`${d.source.path}:${d.source.line}`}</SourceLink>
        </dd>
        {d.inherited_from ? (
          <>
            <dt>inherited from</dt>
            <dd>
              <Link href={`/incidents/${d.inherited_from.id}`}>
                {d.inherited_from.project} {d.inherited_from.ext_id}
              </Link>
            </dd>
          </>
        ) : null}
        {d.group_id ? (
          <>
            <dt>group</dt>
            <dd>
              <Link href={`/incidents/groups#g${d.group_id}`}>group {d.group_id}</Link> <span className="muted small">(similar-wording group, threshold unvalidated)</span>
            </dd>
          </>
        ) : null}
      </dl>
      <h2>Evidence and logs (as committed)</h2>
      <pre className="json">{JSON.stringify({ evidence: d.evidence, logs: d.logs, ...d.extra }, null, 2)}</pre>
      <h2>Similar incidents</h2>
      <Suspense fallback={<p className="muted">loading…</p>}>
        <Similar id={id} />
      </Suspense>
    </>
  );
}

export default function IncidentPage(props: PageProps<"/incidents/[id]">) {
  return (
    <main>
      <p>
        <Link href="/incidents">← incidents</Link>
      </p>
      <Suspense fallback={<p className="muted">loading…</p>}>
        <Detail {...props} />
      </Suspense>
    </main>
  );
}
