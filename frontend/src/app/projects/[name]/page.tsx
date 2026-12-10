import { Suspense } from "react";

import FeatureOffNotice from "@/components/FeatureOffNotice";
import RunsTable, { SplitTabs } from "@/components/RunsTable";
import { apiGet, FeatureOff } from "@/lib/api";
import { SPLITS, type RunList, type Split } from "@/lib/types";

async function ProjectRuns({ params, searchParams }: PageProps<"/projects/[name]">) {
  const { name } = await params;
  const sp = await searchParams;
  const requested = typeof sp.split === "string" && (SPLITS as readonly string[]).includes(sp.split) ? sp.split : null;
  let all: RunList;
  try {
    all = await apiGet<RunList>(`/api/projects/${encodeURIComponent(name)}/runs?limit=1`);
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} />;
    throw e;
  }
  const active = (requested ?? SPLITS.find((s) => all.counts[s] > 0) ?? "unknown") as Split;
  const runs = await apiGet<RunList>(`/api/projects/${encodeURIComponent(name)}/runs?split=${active}&limit=500`);
  return (
    <>
      <h1>{name}</h1>
      <p className="muted">
        {all.total} runs. Each split (dev, held-out, test split (dataset), practice, mixed, unknown) has its own tab; splits are never merged.
      </p>
      <SplitTabs project={name} counts={all.counts} active={active} />
      <RunsTable runs={runs.items} split={active} />
      {runs.total > runs.items.length ? (
        <p className="muted">
          Showing {runs.items.length} of {runs.total}.
        </p>
      ) : null}
    </>
  );
}

export default function Page(props: PageProps<"/projects/[name]">) {
  return (
    <main>
      <Suspense fallback={<p>Loading runs…</p>}>
        <ProjectRuns {...props} />
      </Suspense>
    </main>
  );
}
