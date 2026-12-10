import SplitTag from "./SplitTag";
import type { Cards } from "@/lib/types";

const n = (x: number | undefined) => (x ?? 0).toLocaleString("en-US");

export default function SummaryCards({ cards }: { cards: Cards }) {
  const s = cards.runs_by_split;
  return (
    <div className="cards">
      <div className="card">
        <div className="label">Results (numbers with a source line)</div>
        <div className="value">{n(cards.results)}</div>
        <div className="sub">{cards.projects} projects</div>
      </div>
      <div className="card">
        <div className="label">Incidents (own records)</div>
        <div className="value">{n(cards.incidents_own)}</div>
        <div className="sub">inherited copies not counted twice</div>
      </div>
      <div className="card">
        <div className="label">
          <SplitTag split="heldout" /> runs
        </div>
        <div className="value">{n(s.heldout)}</div>
        <div className="sub">of {n(cards.runs)} runs</div>
      </div>
      <div className="card">
        <div className="label">
          <SplitTag split="dev" /> runs
        </div>
        <div className="value">{n(s.dev)}</div>
        <div className="sub">
          test split (dataset) {n(s.test_split)} · practice {n(s.practice)} · mixed {n(s.mixed)} · unknown{" "}
          {n(s.unknown)}
        </div>
      </div>
    </div>
  );
}
