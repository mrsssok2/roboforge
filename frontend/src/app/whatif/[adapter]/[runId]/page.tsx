import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import FeatureOffNotice from "@/components/FeatureOffNotice";
import SourceLink from "@/components/SourceLink";
import WhatifBanner from "@/components/WhatifBanner";
import WhatifEditor from "@/components/WhatifEditor";
import WhatifItems from "@/components/WhatifItems";
import { apiGet, FeatureOff } from "@/lib/api";
import type { WhatifOutput } from "@/lib/types";

async function Run({ params }: PageProps<"/whatif/[adapter]/[runId]">) {
  const { adapter, runId } = await params;
  if (adapter !== "A1" && adapter !== "A3") notFound();
  let base: WhatifOutput;
  try {
    base = await apiGet<WhatifOutput>(`/api/whatif/runs/${adapter}/${encodeURIComponent(runId)}`);
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} flag="whatif_lab" />;
    throw e;
  }
  return (
    <>
      <h1>
        {base.source.project} · <SourceLink src={base.source}>{base.source.path}</SourceLink>
      </h1>
      <p>
        Original verdict <strong>{base.verdict.original ?? "–"}</strong>; parity with the original thresholds:{" "}
        {base.parity.ok ? "ok (every item and the verdict reproduce)" : "FAILED, this run cannot be re-scored"}.
        {base.verdict.note ? ` ${base.verdict.note}.` : ""}
      </p>
      {base.parity.ok ? (
        <WhatifEditor baseline={base} />
      ) : (
        <>
          <WhatifBanner />
          <ul>
            {base.parity.failures.map((f) => (
              <li key={f.item}>
                {f.item}: {f.reason}
              </li>
            ))}
          </ul>
        </>
      )}
      <h2>Baseline (original thresholds)</h2>
      <WhatifItems items={base.items} />
    </>
  );
}

export default function WhatifRunPage(props: PageProps<"/whatif/[adapter]/[runId]">) {
  return (
    <main>
      <p>
        <Link href="/whatif">← What-if Lab</Link>
      </p>
      <Suspense fallback={<p className="muted">loading…</p>}>
        <Run {...props} />
      </Suspense>
    </main>
  );
}
