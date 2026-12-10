"use client";

import { useEffect, useState } from "react";

import ImportProgress from "./ImportProgress";
import type { Status } from "@/lib/types";

/** Polls /api/status: every 2 s while a job runs, every 15 s otherwise. Nothing when activity_feed is off. */
export default function LiveImport({ initial }: { initial: Status | null }) {
  const [st, setSt] = useState<Status | null>(initial);
  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      let next: Status | null = null;
      try {
        const r = await fetch("/api/status", { cache: "no-store" });
        next = r.ok ? ((await r.json()) as Status) : null;
      } catch {
        next = null;
      }
      if (!alive) return;
      setSt(next);
      timer = setTimeout(tick, next?.running ? 2000 : 15000);
    };
    timer = setTimeout(tick, initial?.running ? 2000 : 15000);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [initial]);
  if (!st) return null;
  return (
    <>
      <ImportProgress running={st.running} />
      {!st.running && st.queued ? <p className="muted small">{st.queued} job(s) queued.</p> : null}
    </>
  );
}
