import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import ResultsTable from "./ResultsTable";
import RunsTable, { SplitTabs } from "./RunsTable";
import type { ResultRow, RunSummary, SourceRef } from "@/lib/types";

const src = (line: number): SourceRef => ({
  project: "gurdy4",
  path: "docs/results/2026-11-29b_claw.md",
  line,
  commit: "bcc7e152b889cd39a2033932abfb3b5a79e275e8",
  url: `/source/gurdy4/docs/results/2026-11-29b_claw.md?commit=bcc7e15#L${line}`,
});

const result = (id: number, split: ResultRow["split"], extra: Partial<ResultRow> = {}): ResultRow => ({
  id,
  kind: "table",
  name: `r${id}`,
  value: 3.7,
  value_text: "3.7",
  unit: "mm",
  threshold: null,
  threshold_text: null,
  ok: null,
  comparator: null,
  split,
  context: null,
  quote: "| 1 | PASS | 3.7 mm |",
  source: src(10 + id),
  ...extra,
});

const run = (id: number, split: RunSummary["split"]): RunSummary => ({
  id,
  name: `docs/results/run${id}.md`,
  title: `run ${id}`,
  kind: "md",
  split,
  date: "2026-11-29",
  date_source: "filename",
  verdict: "2 / 3 PASS",
  verdict_source: src(3),
  n_results: 5,
  truncated: 0,
  source: { ...src(0), line: null },
});

describe("ResultsTable", () => {
  it("puts every number (value and threshold) inside a link to its source line", () => {
    const { container } = render(
      <ResultsTable
        results={[
          result(1, "heldout", { kind: "check", threshold: 0.02, threshold_text: "0.02", ok: true, comparator: "<=" }),
          result(2, "dev"),
          result(3, "unknown"),
        ]}
      />,
    );
    const numCells = container.querySelectorAll("td.num");
    expect(numCells.length).toBe(6);
    for (const cell of numCells) {
      if (cell.textContent === "–") continue; // no threshold
      const a = cell.querySelector("a");
      expect(a, cell.textContent ?? "").not.toBeNull();
      expect(a!.getAttribute("href")).toMatch(/^\/source\/gurdy4\/docs\/results\/.+#L\d+$/);
    }
    // any digit rendered outside a link would be a number without provenance
    for (const td of container.querySelectorAll("td.num")) {
      const outside = Array.from(td.childNodes).filter((n) => n.nodeName !== "A").map((n) => n.textContent).join("");
      expect(outside).not.toMatch(/\d/);
    }
  });

  it("groups by split and never merges them", () => {
    const { container } = render(<ResultsTable results={[result(1, "dev"), result(2, "heldout"), result(3, "dev")]} />);
    const sections = container.querySelectorAll("section[data-split]");
    expect(Array.from(sections).map((s) => s.getAttribute("data-split"))).toEqual(["dev", "heldout"]);
    expect(within(sections[0] as HTMLElement).getAllByRole("row")).toHaveLength(3); // header + 2
  });

  it("says so when nothing was extracted", () => {
    render(<ResultsTable results={[]} />);
    expect(screen.getByText(/No structured results/)).toBeTruthy();
  });
});

describe("RunsTable / SplitTabs", () => {
  it("shows only the active split even if other runs are passed in", () => {
    const { container } = render(<RunsTable runs={[run(1, "dev"), run(2, "heldout"), run(3, "dev")]} split="dev" />);
    const rows = container.querySelectorAll("tbody tr");
    expect(rows).toHaveLength(2);
    for (const r of rows) expect(r.getAttribute("data-split")).toBe("dev");
    for (const a of container.querySelectorAll("tbody td:nth-child(3) a"))
      expect(a.getAttribute("href")).toMatch(/#L3$/);
  });

  it("renders one tab per split with counts and marks the active one", () => {
    render(<SplitTabs project="gurdy4" counts={{ dev: 8, heldout: 13, test_split: 2, practice: 0, mixed: 7, unknown: 14 }} active="heldout" />);
    const tabs = screen.getAllByRole("link");
    expect(tabs.map((t) => t.textContent)).toEqual([
      "Dev 8",
      "Held-out 13",
      "Test split (dataset) 2",
      "Practice 0",
      "Mixed 7",
      "Unknown 14",
    ]);
    expect(tabs[1].getAttribute("aria-current")).toBe("page");
  });
});
