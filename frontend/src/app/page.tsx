import Link from "next/link";
import { Suspense } from "react";

import ActivityFeed from "@/components/ActivityFeed";
import FeatureOffNotice from "@/components/FeatureOffNotice";
import HealthStatus from "@/components/HealthStatus";
import HeldoutBars from "@/components/HeldoutBars";
import IncidentTimeline from "@/components/IncidentTimeline";
import LiveImport from "@/components/LiveImport";
import SplitTag from "@/components/SplitTag";
import SummaryCards from "@/components/SummaryCards";
import { apiGet, FeatureOff } from "@/lib/api";
import { SPLITS, type ActivityEvent, type Overview as OverviewT, type ProjectSummary, type Status } from "@/lib/types";

function pct([a, b]: [number, number]) {
  return b ? `${a} / ${b}` : "–";
}

async function Projects() {
  let projects: ProjectSummary[];
  try {
    projects = await apiGet<ProjectSummary[]>("/api/projects");
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} />;
    throw e;
  }
  if (!projects.length) return <p className="muted">Nothing imported yet (POST /api/import with flag `importer`).</p>;
  return (
    <table className="projects">
      <thead>
        <tr>
          <th>project</th>
          <th>commit</th>
          {SPLITS.map((s) => (
            <th key={s}>
              <SplitTag split={s} />
            </th>
          ))}
          <th>results</th>
          <th>incidents (own)</th>
          <th>md / json coverage</th>
        </tr>
      </thead>
      <tbody>
        {projects.map((p) => (
          <tr key={p.name}>
            <td>
              <Link href={`/projects/${encodeURIComponent(p.name)}`}>{p.name}</Link>
              {p.fork_of ? <div className="muted small">fork of {p.fork_of}</div> : null}
            </td>
            <td>
              <code title={p.commit}>{p.commit.slice(0, 7)}</code>
            </td>
            {SPLITS.map((s) => (
              <td key={s} className="num">
                {p.runs_by_split[s] ?? 0}
              </td>
            ))}
            <td className="num">{p.results}</td>
            <td className="num">
              {p.incidents.all} ({p.incidents.own})
            </td>
            <td className="num small">
              {pct(p.coverage.results_md)} · {pct(p.coverage.summary_json)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

async function optional<T>(path: string): Promise<T | null> {
  try {
    return await apiGet<T>(path);
  } catch (e) {
    if (e instanceof FeatureOff) return null; // flag off: the view is simply not shown
    throw e;
  }
}

async function Overview() {
  const [ov, feed, status] = await Promise.all([
    optional<OverviewT>("/api/overview"),
    optional<{ events: ActivityEvent[] }>("/api/activity?limit=12"),
    optional<Status>("/api/status"),
  ]);
  const now = new Date();
  return (
    <>
      {status ? <LiveImport initial={status} /> : null}
      {ov ? (
        <>
          <SummaryCards cards={ov.cards} />
          <div className="grid-2">
            <IncidentTimeline buckets={ov.incidents_per_week} undated={ov.incidents_undated} />
            <IncidentTimeline
              buckets={ov.results_per_week}
              undated={ov.results_undated}
              noun="results"
              title="Results per week, stacked by project (week of the run's date)"
            />
          </div>
          <div style={{ marginTop: "1rem" }}>
            <HeldoutBars verdicts={ov.heldout_verdicts} note={ov.heldout_note} />
          </div>
        </>
      ) : null}
      {feed ? (
        <section>
          <h2>Activity</h2>
          <div className="panel">
            <ActivityFeed events={feed.events} now={now} />
          </div>
        </section>
      ) : null}
    </>
  );
}

export default function Home() {
  return (
    <main>
      <div className="page-head">
        <h1>Overview</h1>
        <span className="muted small">
          Counts from the last import; every number on a run page links to its committed source line.
        </span>
      </div>
      <Suspense fallback={<p className="muted">Loading overview…</p>}>
        <Overview />
      </Suspense>
      <h2>Projects</h2>
      <Suspense fallback={<p>Loading projects…</p>}>
        <div className="table-scroll panel">
          <Projects />
        </div>
      </Suspense>
      <h2>System</h2>
      <div className="panel">
        <HealthStatus />
      </div>
    </main>
  );
}
