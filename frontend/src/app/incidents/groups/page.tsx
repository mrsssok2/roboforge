import Link from "next/link";
import { Suspense } from "react";

import GroupThreshold from "@/components/GroupThreshold";
import FeatureOffNotice from "@/components/FeatureOffNotice";
import IncidentTable from "@/components/IncidentTable";
import { apiGet, FeatureOff } from "@/lib/api";
import type { GroupList } from "@/lib/types";

async function Groups() {
  let g: GroupList;
  try {
    g = await apiGet<GroupList>("/api/incidents/groups");
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} flag="incident_explorer" />;
    throw e;
  }
  if (!g.groups.length) return <p className="muted">No groups built yet (python -m roboforge.embed groups).</p>;
  const first = g.groups[0];
  return (
    <>
      <p className="notice">
        {g.groups.length} groups, {first.method}, <GroupThreshold threshold={first.threshold} />, model {first.model}. {g.note}. Groups
        are unlabelled (LLM labels are S6).
      </p>
      {g.groups.map((grp) => (
        <section key={grp.id} id={`g${grp.id}`}>
          <h2>
            Group {grp.id}: {grp.size} incidents · {grp.projects.join(", ")} · mean similarity{" "}
            {grp.mean_similarity.toFixed(2)}
          </h2>
          <IncidentTable items={grp.members} />
        </section>
      ))}
    </>
  );
}

export default function GroupsPage() {
  return (
    <main>
      <p>
        <Link href="/incidents">← incidents</Link>
      </p>
      <h1>Similar-incident groups</h1>
      <Suspense fallback={<p className="muted">loading…</p>}>
        <Groups />
      </Suspense>
    </main>
  );
}
