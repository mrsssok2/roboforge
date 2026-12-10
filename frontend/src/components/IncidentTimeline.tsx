"use client";

import { useEffect, useRef, useState } from "react";

import type { TimelineBucket } from "@/lib/types";

/** Fixed palette slot per project: colour follows the entity, never its rank or the current filter. */
const PROJECT_ORDER = ["gurdy2", "gurdy3", "gurdy4", "humanoid", "humanoid2"] as const;
export function seriesSlot(project: string): number {
  return (PROJECT_ORDER as readonly string[]).indexOf(project) + 1; // 0 = not a known project (neutral)
}

export type Week = { week: string; byProject: Record<string, number>; total: number };

const DAY = 86_400_000;
function addDays(iso: string, d: number) {
  return new Date(Date.parse(`${iso}T00:00:00Z`) + d * DAY).toISOString().slice(0, 10);
}

/** Buckets (week x project x status) -> one entry per ISO week from first to last, empty weeks as zeros. */
export function stackWeeks(buckets: Pick<TimelineBucket, "week" | "project" | "count">[]): {
  weeks: Week[];
  projects: string[];
  max: number;
} {
  const map = new Map<string, Record<string, number>>();
  const seen = new Set<string>();
  for (const b of buckets) {
    const row = map.get(b.week) ?? {};
    row[b.project] = (row[b.project] ?? 0) + b.count;
    map.set(b.week, row);
    seen.add(b.project);
  }
  const keys = [...map.keys()].sort();
  const weeks: Week[] = [];
  if (keys.length) {
    for (let w = keys[0]; w <= keys[keys.length - 1]; w = addDays(w, 7)) {
      const byProject = map.get(w) ?? {};
      weeks.push({ week: w, byProject, total: Object.values(byProject).reduce((a, b) => a + b, 0) });
    }
  }
  const projects = [...seen].sort((a, b) => (seriesSlot(a) || 99) - (seriesSlot(b) || 99) || a.localeCompare(b));
  return { weeks, projects, max: Math.max(0, ...weeks.map((w) => w.total)) };
}

function niceStep(max: number) {
  const raw = Math.max(1, max) / 4;
  const p = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((m) => m * p).find((s) => s >= raw)!;
}

function fmtWeek(iso: string) {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
}

/** viewBox width for a container of `px` CSS pixels: narrow layout on phones keeps the axis text readable
 *  (the SVG scales as a whole, so a 760-wide drawing on a 340 px screen shrinks 15 px labels to ~7 px). */
export function chartWidth(px: number): number {
  return px > 0 && px < 560 ? 400 : 760;
}
const H = 240;
const M = { top: 12, right: 8, bottom: 32, left: 48 };
const GAP = 2; // surface gap between stacked segments and adjacent columns
const R = 4; // rounded data end (top of the stack only)

function segPath(x: number, y: number, w: number, h: number, round: boolean) {
  if (!round || h < R) return `M${x},${y}h${w}v${h}h${-w}Z`;
  return `M${x},${y + h}V${y + R}Q${x},${y} ${x + R},${y}H${x + w - R}Q${x + w},${y} ${x + w},${y + R}V${y + h}Z`;
}

type Tip = { x: number; y: number; week: Week };

export default function IncidentTimeline({
  buckets,
  undated,
  noun = "incidents",
  title = "Incidents per week, stacked by project (own records; inherited copies not counted twice)",
}: {
  buckets: Pick<TimelineBucket, "week" | "project" | "count">[];
  undated: number;
  noun?: string;
  title?: string;
}) {
  const { weeks, projects, max } = stackWeeks(buckets);
  const [tip, setTip] = useState<Tip | null>(null);
  const [W, setW] = useState(760);
  const plotRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = plotRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => setW(chartWidth(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  if (!weeks.length) return <p className="muted">No dated {noun}.</p>;
  const step = niceStep(max);
  const top = Math.ceil(max / step) * step;
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step);
  const pw = W - M.left - M.right;
  const ph = H - M.top - M.bottom;
  const col = pw / weeks.length;
  const bw = Math.max(2, Math.min(28, col - GAP));
  const y = (v: number) => M.top + ph - (v / top) * ph;
  const labelEvery = Math.ceil(weeks.length / (W < 500 ? 5 : 10));

  return (
    <figure className="viz-root timeline">
      <figcaption>{title}</figcaption>
      <ul className="legend" aria-label="legend">
        {projects.map((p) => (
          <li key={p}>
            <span className="swatch" style={{ background: `var(--series-${seriesSlot(p)})` }} aria-hidden />
            {p}
          </li>
        ))}
      </ul>
      <div className="plot" ref={plotRef} onPointerLeave={() => setTip(null)}>
        <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label={`${noun} per week chart`}>
          {ticks.map((t) => (
            <g key={t} aria-hidden>
              <line x1={M.left} x2={W - M.right} y1={y(t)} y2={y(t)} className="grid" />
              <text x={M.left - 6} y={y(t) + 4} textAnchor="end" className="tick">
                {top >= 10_000 && t > 0 ? `${t / 1000}K` : t.toLocaleString("en-US")}
              </text>
            </g>
          ))}
          {weeks.map((w, i) => {
            const x = M.left + i * col + (col - bw) / 2;
            const present = projects.filter((p) => (w.byProject[p] ?? 0) > 0);
            let acc = 0;
            return (
              <g key={w.week}>
                {i % labelEvery === 0 ? (
                  <text x={x + bw / 2} y={H - 8} textAnchor="middle" className="tick" aria-hidden>
                    {fmtWeek(w.week)}
                  </text>
                ) : null}
                {present.map((p, k) => {
                  const v = w.byProject[p];
                  const y0 = y(acc);
                  acc += v;
                  const y1 = y(acc);
                  const h = Math.max(1, y0 - y1 - (k > 0 ? GAP : 0));
                  const show = () => setTip({ x: x + bw / 2, y: y(w.total), week: w });
                  return (
                    <path
                      key={p}
                      data-mark
                      role="img"
                      tabIndex={0}
                      aria-label={`${p}: ${v} ${noun}, week of ${w.week}`}
                      d={segPath(x, y1, bw, h, k === present.length - 1)}
                      fill={`var(--series-${seriesSlot(p)})`}
                      className="mark"
                      onPointerMove={show}
                      onFocus={show}
                      onBlur={() => setTip(null)}
                    />
                  );
                })}
              </g>
            );
          })}
          <line x1={M.left} x2={W - M.right} y1={y(0)} y2={y(0)} className="axis" aria-hidden />
        </svg>
        {tip ? (
          <div
            role="tooltip"
            className="tooltip"
            style={{ left: `${(tip.x / W) * 100}%`, top: `${(tip.y / H) * 100}%` }}
          >
            <div className="muted small">week of {tip.week.week}</div>
            {projects
              .filter((p) => tip.week.byProject[p])
              .map((p) => (
                <div key={p} className="tip-row">
                  <span className="line-key" style={{ background: `var(--series-${seriesSlot(p)})` }} aria-hidden />
                  <strong>{tip.week.byProject[p]}</strong> <span className="muted">{p}</span>
                </div>
              ))}
            <div className="small">
              <strong>{tip.week.total}</strong> <span className="muted">total</span>
            </div>
          </div>
        ) : null}
      </div>
      {undated ? (
        <p className="muted small">
          {undated.toLocaleString("en-US")} {noun} have no date and are not in the chart.
        </p>
      ) : null}
      <details>
        <summary>Table view</summary>
        <table aria-label={`${noun} per week`}>
          <thead>
            <tr>
              <th>week of</th>
              {projects.map((p) => (
                <th key={p}>{p}</th>
              ))}
              <th>total</th>
            </tr>
          </thead>
          <tbody>
            {weeks.map((w) => (
              <tr key={w.week}>
                <td>{w.week}</td>
                {projects.map((p) => (
                  <td key={p} className="num">
                    {w.byProject[p] ?? 0}
                  </td>
                ))}
                <td className="num">{w.total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
