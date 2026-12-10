import Link from "next/link";
import { Suspense } from "react";

import FeatureOffNotice from "@/components/FeatureOffNotice";
import IncidentTable from "@/components/IncidentTable";
import IncidentTimeline from "@/components/IncidentTimeline";
import { apiGet, FeatureOff } from "@/lib/api";
import { ROOT_CAUSE_STATUSES, type IncidentList, type Timeline } from "@/lib/types";

const PROJECTS = ["gurdy2", "gurdy3", "gurdy4", "humanoid", "humanoid2"];
const KEYS = ["q", "project", "status", "from", "to", "include_inherited"] as const;

function str(v: string | string[] | undefined) {
  return typeof v === "string" ? v : "";
}

async function Explorer({ searchParams }: PageProps<"/incidents">) {
  const sp = await searchParams;
  const qs = new URLSearchParams();
  for (const k of KEYS) if (str(sp[k])) qs.set(k, str(sp[k]));
  qs.set("limit", "200");
  let list: IncidentList;
  let tl: Timeline;
  try {
    [list, tl] = await Promise.all([
      apiGet<IncidentList>(`/api/incidents?${qs}`),
      apiGet<Timeline>("/api/incidents/timeline"),
    ]);
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} flag="incident_explorer" />;
    throw e;
  }
  return (
    <>
      <IncidentTimeline buckets={tl.buckets} undated={tl.undated} />
      <form className="searchbar" method="get" action="/incidents">
        <label>
          search
          <input name="q" defaultValue={str(sp.q)} placeholder="claw takeoff slip" />
        </label>
        <label>
          project
          <select name="project" defaultValue={str(sp.project)}>
            <option value="">all</option>
            {PROJECTS.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <label>
          root cause
          <select name="status" defaultValue={str(sp.status)}>
            <option value="">any</option>
            {ROOT_CAUSE_STATUSES.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>
          from
          <input type="date" name="from" defaultValue={str(sp.from)} />
        </label>
        <label>
          to
          <input type="date" name="to" defaultValue={str(sp.to)} />
        </label>
        <label>
          <span>
            <input type="checkbox" name="include_inherited" value="true" defaultChecked={!!str(sp.include_inherited)} />{" "}
            inherited copies
          </span>
        </label>
        <button type="submit">search</button>
      </form>
      <p className="muted">
        {list.total} incidents{list.search ? ` (${list.search}, best match first)` : ""}
        {list.total > list.items.length ? `, first ${list.items.length} shown` : ""}.
      </p>
      <IncidentTable items={list.items} />
    </>
  );
}

export default function IncidentsPage(props: PageProps<"/incidents">) {
  return (
    <main>
      <h1>Incidents</h1>
      <p className="muted">
        Every record of <code>docs/incidents/incidents.jsonl</code> in the five projects, linked to its committed line.{" "}
        <Link href="/incidents/groups">Similar-incident groups</Link>
      </p>
      <Suspense fallback={<p className="muted">loading…</p>}>
        <Explorer {...props} />
      </Suspense>
    </main>
  );
}
