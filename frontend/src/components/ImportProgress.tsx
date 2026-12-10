import type { RunningJob } from "@/lib/types";

/** Progress of the running import (written by the worker while it works). Nothing when no job runs. */
export default function ImportProgress({ running }: { running: RunningJob | null }) {
  if (!running) return null;
  const p = running.progress ?? {};
  const pct = p.files_total ? Math.round(((p.files_done ?? 0) / p.files_total) * 100) : 0;
  return (
    <div className="progress" role="status">
      <strong>
        {running.kind === "embed" ? "Embedding" : "Importing"} {p.project ?? running.project ?? "all projects"}
      </strong>{" "}
      <span className="muted">
        ({running.trigger}) · {p.phase ?? "starting"}
        {p.files_total ? ` · ${p.files_done ?? 0} / ${p.files_total} files` : ""}
        {p.numbers_checked ? ` · ${p.numbers_checked.toLocaleString("en-US")} numbers checked` : ""}
      </span>
      <div className="bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
        <span style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
