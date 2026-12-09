"use client";

import { useEffect, useState } from "react";

export type Health = {
  status: "ok" | "degraded";
  db: { ok: boolean; server?: string; pgvector?: string | null; error?: string };
  flags: Record<string, boolean>;
};

type State = { kind: "loading" } | { kind: "loaded"; health: Health } | { kind: "error"; message: string };

export default function HealthStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetch("/api/health", { cache: "no-store" })
      .then(async (r) => {
        const body = (await r.json()) as Health; // 503 still carries a health body
        if (!cancelled) setState({ kind: "loaded", health: body });
      })
      .catch((e: unknown) => {
        if (!cancelled) setState({ kind: "error", message: e instanceof Error ? e.message : String(e) });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.kind === "loading") return <p>Checking API…</p>;
  if (state.kind === "error") return <p className="bad">API unreachable: {state.message}</p>;

  const { health } = state;
  const flags = Object.entries(health.flags);
  return (
    <section aria-label="health">
      <p>
        API: <strong className={health.status === "ok" ? "ok" : "bad"}>{health.status}</strong>
      </p>
      <table>
        <tbody>
          <tr>
            <th>Database</th>
            <td>{health.db.ok ? health.db.server : `down (${health.db.error ?? "unknown"})`}</td>
          </tr>
          <tr>
            <th>pgvector</th>
            <td>{health.db.pgvector ?? "not installed"}</td>
          </tr>
          <tr>
            <th>Feature flags on</th>
            <td>
              {flags.filter(([, on]) => on).map(([n]) => n).join(", ") || `none (${flags.length} flags, all off)`}
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  );
}
