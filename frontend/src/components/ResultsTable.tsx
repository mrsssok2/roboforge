import SourceLink from "@/components/SourceLink";
import { SPLIT_LABEL, SPLITS, type ResultRow } from "@/lib/types";

function OkCell({ ok }: { ok: boolean | null }) {
  if (ok === null) return <td className="muted">–</td>;
  return <td className={ok ? "ok" : "bad"}>{ok ? "yes" : "no"}</td>;
}

/** Results grouped by their own split (never merged). Values are shown exactly as written in the source. */
export default function ResultsTable({ results }: { results: ResultRow[] }) {
  const groups = SPLITS.map((s) => [s, results.filter((r) => r.split === s)] as const).filter(([, rs]) => rs.length);
  if (!groups.length) return <p className="muted">No structured results extracted from this file.</p>;
  return (
    <>
      {groups.map(([split, rows]) => (
        <section key={split} data-split={split}>
          <h3>
            {SPLIT_LABEL[split]} <span className="muted">({rows.length})</span>
          </h3>
          <table className="results">
            <thead>
              <tr>
                <th>name</th>
                <th>value</th>
                <th>threshold</th>
                <th>ok</th>
                <th>section</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} data-kind={r.kind}>
                  <td>{r.name}</td>
                  <td className="num">
                    <SourceLink src={r.source}>
                      {r.value_text}
                      {r.unit ? ` ${r.unit}` : ""}
                    </SourceLink>
                  </td>
                  <td className="num">
                    {r.threshold_text !== null ? (
                      <SourceLink src={r.source}>
                        {r.comparator ? `${r.comparator} ` : ""}
                        {r.threshold_text}
                      </SourceLink>
                    ) : (
                      <span className="muted">–</span>
                    )}
                  </td>
                  <OkCell ok={r.ok} />
                  <td className="muted small">{r.context ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
    </>
  );
}
