import type { HeldoutVerdict } from "@/lib/types";

/** Held-out headline verdicts as written ("a / b PASS"): one bar per held-out set, a / b at the end, the set name
 *  links to its committed line. Only real numbers: sets without such a line are not shown (see the note). */
export default function HeldoutBars({ verdicts, note }: { verdicts: HeldoutVerdict[]; note: string }) {
  return (
    <figure className="viz-root hbars">
      <figcaption>Held-out pass counts, as written in the results</figcaption>
      {verdicts.length ? (
        verdicts.map((v) => (
          <div className="hbar-row" key={`${v.run_id}-${v.source.line}`}>
            <a href={v.source.url} title={`${v.project} ${v.source.path}:${v.source.line}`}>
              {v.project} · {v.set}
            </a>
            <div className="hbar-track" aria-hidden>
              <div className="hbar-fill" style={{ width: `${(v.passed / v.total) * 100}%` }} />
            </div>
            <span className="num">
              {v.passed} / {v.total}
            </span>
          </div>
        ))
      ) : (
        <p className="muted">No machine-readable held-out verdicts.</p>
      )}
      <p className="muted small">{note}.</p>
      <details>
        <summary>Table view</summary>
        <table aria-label="held-out verdicts">
          <thead>
            <tr>
              <th>project</th>
              <th>held-out set</th>
              <th>date</th>
              <th>passed</th>
              <th>tries</th>
            </tr>
          </thead>
          <tbody>
            {verdicts.map((v) => (
              <tr key={`${v.run_id}-${v.source.line}`}>
                <td>{v.project}</td>
                <td>{v.set}</td>
                <td>{v.date ?? "–"}</td>
                <td className="num">{v.passed}</td>
                <td className="num">{v.total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
