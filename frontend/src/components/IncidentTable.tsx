import Link from "next/link";

import SourceLink from "./SourceLink";
import type { IncidentBrief } from "@/lib/types";

/** Status words come only from the project's own record (never guessed); "unstated" when it gave none. */
export function StatusBadge({ status }: { status: IncidentBrief["root_cause_status"] }) {
  return <span className={`badge status-${status}`}>{status}</span>;
}

export default function IncidentTable({ items }: { items: IncidentBrief[] }) {
  const sim = items.some((i) => i.similarity !== undefined);
  return (
    <div className="table-scroll">
      <table className="incidents">
        <thead>
          <tr>
            {sim ? <th>similarity</th> : null}
            <th>incident</th>
            <th>date</th>
            <th>symptom</th>
            <th>root cause</th>
            <th>source</th>
          </tr>
        </thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.id}>
              {sim ? <td className="num">{i.similarity?.toFixed(2)}</td> : null}
              <td>
                <Link href={`/incidents/${i.id}`}>{i.ext_id}</Link>
                <div className="muted small">
                  {i.project}
                  {i.inherited ? " · inherited copy" : ""}
                </div>
              </td>
              <td className="small">{i.date ?? i.date_raw ?? "–"}</td>
              <td>{i.symptom}</td>
              <td>
                <StatusBadge status={i.root_cause_status} /> {i.root_cause}
              </td>
              <td className="small">
                <SourceLink src={i.source}>{`${i.source.path.split("/").pop()}:${i.source.line}`}</SourceLink>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
