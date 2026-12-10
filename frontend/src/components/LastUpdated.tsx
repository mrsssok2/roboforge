"use client";

import { useEffect, useState } from "react";

import { timeAgo } from "@/lib/time";
import type { Status } from "@/lib/types";

/** "last updated X min ago". First render uses the server's status and the server's `now` (same words on server and
 *  client, no hydration mismatch); then refreshes /api/status every 30 s. */
export default function LastUpdated({ initial }: { initial: Status }) {
  const [st, setSt] = useState<Status>(initial);
  const [now, setNow] = useState<Date>(() => new Date(initial.now));
  useEffect(() => {
    let alive = true;
    const t = setInterval(async () => {
      try {
        const r = await fetch("/api/status", { cache: "no-store" });
        if (r.ok && alive) setSt((await r.json()) as Status);
      } catch {
        // keep the last value; the time below still advances
      }
      if (alive) setNow(new Date());
    }, 30_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);
  return (
    <div className="last-updated" title={st.last_update ?? undefined}>
      {st.running ? <span className="live-dot" aria-hidden /> : null}
      last updated {timeAgo(st.last_update, now)}
      {st.auto_import ? " · auto-import on" : ""}
    </div>
  );
}
