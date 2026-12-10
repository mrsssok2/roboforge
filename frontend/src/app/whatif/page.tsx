import Link from "next/link";
import { Suspense } from "react";

import FeatureOffNotice from "@/components/FeatureOffNotice";
import SplitTag from "@/components/SplitTag";
import WhatifBanner from "@/components/WhatifBanner";
import { apiGet, FeatureOff } from "@/lib/api";
import type { WhatifRunRow } from "@/lib/types";

type Adapters = {
  label: string;
  adapters: { id: "A1" | "A3"; name: string; what: string }[];
};

async function Lists() {
  let ad: Adapters;
  try {
    ad = await apiGet<Adapters>("/api/whatif/adapters");
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} flag="whatif_lab" />;
    throw e;
  }
  const lists = await Promise.all(
    ad.adapters.map((a) => apiGet<{ runs: WhatifRunRow[] }>(`/api/whatif/runs?adapter=${a.id}`)),
  );
  return (
    <>
      {ad.adapters.map((a, n) => {
        const runs = lists[n].runs;
        const ok = runs.filter((r) => r.parity_ok).length;
        return (
          <section key={a.id}>
            <h2>
              {a.id}: {a.name}
            </h2>
            <p className="muted small">
              {a.what}. Parity with the original thresholds: {ok} / {runs.length} runs.
            </p>
            <table>
              <thead>
                <tr>
                  <th>run</th>
                  <th>split</th>
                  <th>original verdict</th>
                  <th>parity</th>
                  <th>re-scorable items</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.run_id}>
                    <td>
                      {r.parity_ok ? <Link href={`/whatif/${a.id}/${r.run_id}`}>{r.path}</Link> : <span>{r.path}</span>}
                      <div className="muted small">
                        {r.project}
                        {r.family ? ` · ${r.family}` : ""}
                      </div>
                    </td>
                    <td>
                      <SplitTag split={r.split} />
                    </td>
                    <td>{r.verdict ?? "–"}</td>
                    <td>
                      {r.parity_ok ? "ok" : `refused: ${r.parity_failures[0]?.item} (${r.parity_failures[0]?.reason})`}
                    </td>
                    <td className="num">
                      {r.rescorable} / {r.items}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        );
      })}
    </>
  );
}

export default function WhatifPage() {
  return (
    <main>
      <h1>What-if Lab</h1>
      <WhatifBanner />
      <Suspense fallback={<p className="muted">loading…</p>}>
        <Lists />
      </Suspense>
    </main>
  );
}
