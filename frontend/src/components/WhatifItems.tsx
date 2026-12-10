import SourceLink from "./SourceLink";
import { WHATIF_LABEL, type WhatifItem } from "@/lib/types";

function verdict(v: boolean | null) {
  return v === null ? "–" : v ? "pass" : "fail";
}

function show(v: unknown) {
  return typeof v === "number" ? String(Number(v.toPrecision(6))) : JSON.stringify(v);
}

export default function WhatifItems({ items }: { items: WhatifItem[] }) {
  return (
    <table className="whatif-items">
      <caption>Per item: original vs re-scored ({WHATIF_LABEL})</caption>
      <thead>
        <tr>
          <th>item</th>
          <th>status</th>
          <th>original</th>
          <th>what-if</th>
          <th>comparison</th>
        </tr>
      </thead>
      <tbody>
        {items.map((i) => (
          <tr key={i.key} className={i.flipped ? "flipped" : undefined}>
            <td>
              {i.name ?? i.key}
              {i.source ? (
                <div className="small">
                  <SourceLink src={i.source}>{`line ${i.source.line}`}</SourceLink>
                </div>
              ) : null}
            </td>
            <td className="small">{i.status.replace("_", " ")}</td>
            <td>{verdict(i.original)}</td>
            <td>
              {verdict(i.rescored)} {i.flipped ? <span className="badge flip">FLIPPED</span> : null}
            </td>
            <td className="small">
              {i.conds.length
                ? i.conds.map((c) => (
                    <div key={c.threshold + c.value_path}>
                      {show(c.value)} {c.cmp} {c.threshold} = {show(c.whatif_threshold)}
                      {JSON.stringify(c.whatif_threshold) !== JSON.stringify(c.original_threshold)
                        ? ` (was ${show(c.original_threshold)})`
                        : ""}
                    </div>
                  ))
                : (i.note ?? "")}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
