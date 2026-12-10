import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import IncidentTable from "./IncidentTable";
import IncidentTimeline, { seriesSlot, stackWeeks } from "./IncidentTimeline";
import type { IncidentBrief, TimelineBucket } from "@/lib/types";

const inc = (id: number, extra: Partial<IncidentBrief> = {}): IncidentBrief => ({
  id,
  project: "gurdy4",
  ext_id: `INC-000${id}`,
  date: "2026-11-29",
  date_raw: "2026-11-29",
  robot: "gurdy4",
  symptom: "box lost at takeoff",
  root_cause: "pad creep",
  root_cause_status: "partial",
  inherited: false,
  source: {
    project: "gurdy4",
    path: "docs/incidents/incidents.jsonl",
    line: id,
    commit: "bcc7e152b889cd39a2033932abfb3b5a79e275e8",
    url: `/source/gurdy4/docs/incidents/incidents.jsonl?commit=bcc7e15#L${id}`,
  },
  ...extra,
});

const buckets: TimelineBucket[] = [
  { week: "2026-11-23", project: "gurdy4", status: "partial", count: 2 },
  { week: "2026-11-23", project: "gurdy4", status: "confirmed", count: 1 },
  { week: "2026-11-23", project: "gurdy3", status: "confirmed", count: 4 },
  { week: "2026-12-07", project: "humanoid", status: "unstated", count: 1 },
];

describe("stackWeeks", () => {
  it("sums statuses per project and fills empty weeks with zeros", () => {
    const { weeks, max } = stackWeeks(buckets);
    expect(weeks.map((w) => w.week)).toEqual(["2026-11-23", "2026-11-30", "2026-12-07"]);
    expect(weeks[0].byProject).toMatchObject({ gurdy3: 4, gurdy4: 3 });
    expect(weeks[1].total).toBe(0);
    expect(max).toBe(7);
  });
});

describe("seriesSlot", () => {
  it("pins each project to the same palette slot whatever is filtered", () => {
    expect(seriesSlot("gurdy2")).toBe(1);
    expect(seriesSlot("humanoid2")).toBe(5);
    expect(seriesSlot("other")).toBe(0);
  });
});

describe("IncidentTimeline", () => {
  it("has a legend, one focusable mark per non-empty segment, and a table view", () => {
    render(<IncidentTimeline buckets={buckets} undated={2} />);
    const legend = screen.getByRole("list", { name: "legend" });
    expect(within(legend).getAllByRole("listitem").map((li) => li.textContent)).toEqual(
      expect.arrayContaining(["gurdy3", "gurdy4", "humanoid"]),
    );
    const marks = screen.getAllByRole("img").filter((e) => e.hasAttribute("data-mark"));
    expect(marks).toHaveLength(3); // gurdy3 + gurdy4 in week 1, humanoid in week 3
    const table = screen.getByRole("table", { name: /incidents per week/i });
    expect(within(table).getAllByRole("row")).toHaveLength(4); // header + 3 weeks
    expect(screen.getByText(/2 incidents have no date/)).toBeTruthy();
  });

  it("shows a tooltip listing every project of that week on focus, value first", () => {
    render(<IncidentTimeline buckets={buckets} undated={0} />);
    const mark = screen.getAllByRole("img").find((e) => e.getAttribute("aria-label")?.startsWith("gurdy4"))!;
    fireEvent.focus(mark);
    const tip = screen.getByRole("tooltip");
    expect(tip.textContent).toContain("week of 2026-11-23");
    expect(tip.textContent).toMatch(/3\s*gurdy4/);
    expect(tip.textContent).toMatch(/4\s*gurdy3/);
  });
});

describe("IncidentTable", () => {
  it("links each incident to its page and its jsonl source line, marks inherited copies", () => {
    render(<IncidentTable items={[inc(1), inc(2, { inherited: true, project: "humanoid2" })]} />);
    expect(screen.getAllByRole("link", { name: "INC-0001" })[0].getAttribute("href")).toBe("/incidents/1");
    const src = screen.getAllByRole("link", { name: /jsonl:1/ })[0];
    expect(src.getAttribute("href")).toContain("#L1");
    expect(screen.getByText(/inherited/)).toBeTruthy();
    expect(screen.getAllByText("partial")).toHaveLength(2);
  });

  it("shows similarity when present", () => {
    render(<IncidentTable items={[inc(3, { similarity: 0.8123 })]} />);
    expect(screen.getByText("0.81")).toBeTruthy();
  });
});

describe("GroupThreshold", () => {
  it("always says the grouping threshold is unvalidated", async () => {
    const { default: GroupThreshold } = await import("./GroupThreshold");
    render(<GroupThreshold threshold={0.9} />);
    expect(screen.getByText(/threshold 0\.90 \(unvalidated\)/)).toBeTruthy();
  });
});
