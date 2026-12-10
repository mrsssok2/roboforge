import Link from "next/link";
import { Suspense } from "react";

import FeatureOffNotice from "@/components/FeatureOffNotice";
import HealthStatus from "@/components/HealthStatus";
import { apiGet, FeatureOff } from "@/lib/api";
import { SPLIT_LABEL, SPLITS, type ProjectSummary } from "@/lib/types";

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
            <th key={s}>{SPLIT_LABEL[s]} runs</th>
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

export default function Home() {
  return (
    <main>
      <h1>Projects</h1>
      <p className="muted">
        Counts from the last import. Every result number on the run pages links to its committed source line.
      </p>
      <Suspense fallback={<p>Loading projects…</p>}>
        <Projects />
      </Suspense>
      <h2>System</h2>
      <HealthStatus />
    </main>
  );
}
