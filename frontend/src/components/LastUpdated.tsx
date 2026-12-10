"use client";

import { useEffect, useState } from "react";

import { timeAgo } from "@/lib/time";
import type { Status } from "@/lib/types";

/** "last updated X min ago" from /api/status (flag activity_feed); renders nothing when the flag is off. */
export default function LastUpdated() {
  const [st, setSt] = useState<Status | null>(null);
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const r = await fetch("/api/status", { cache: "no-store" });
        if (alive) setSt(r.ok ? ((await r.json()) as Status) : null);
      } catch {
        if (alive) setSt(null);
      }
      if (alive) setNow(new Date());
    };
    load();
    const t = setInterval(load, 30_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);
  if (!st || !now) return null;
  return (
    <div className="last-updated" title={st.last_update ?? undefined}>
      {st.running ? <span className="live-dot" aria-hidden /> : null}
      last updated {timeAgo(st.last_update, now)}
      {st.auto_import ? " · auto-import on" : ""}
    </div>
  );
}
