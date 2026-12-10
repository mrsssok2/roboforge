import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import ActivityFeed from "./ActivityFeed";
import HeldoutBars from "./HeldoutBars";
import ImportProgress from "./ImportProgress";
import Sidebar from "./Sidebar";
import SplitTag from "./SplitTag";
import SummaryCards from "./SummaryCards";
import { timeAgo } from "@/lib/time";

vi.mock("next/navigation", () => ({ usePathname: () => "/incidents/12" }));

const src = { project: "gurdy4", path: "docs/results/x.md", line: 3, commit: "bcc7e15", url: "/source/gurdy4/x#L3" };

describe("timeAgo", () => {
  const now = new Date("2026-12-10T12:00:00Z");
  it("says seconds, minutes, hours, days", () => {
    expect(timeAgo("2026-12-10T11:59:30Z", now)).toBe("just now");
    expect(timeAgo("2026-12-10T11:55:00Z", now)).toBe("5 min ago");
    expect(timeAgo("2026-12-10T09:00:00Z", now)).toBe("3 h ago");
    expect(timeAgo("2026-12-08T12:00:00Z", now)).toBe("2 days ago");
    expect(timeAgo(null, now)).toBe("never");
  });
});

describe("Sidebar", () => {
  it("highlights the section of the current page and marks Ask as not built", () => {
    render(<Sidebar />);
    const nav = screen.getByRole("navigation", { name: "main" });
    expect(
      within(nav)
        .getByRole("link", { name: /incidents/i })
        .getAttribute("aria-current"),
    ).toBe("page");
    expect(
      within(nav)
        .getByRole("link", { name: /projects/i })
        .getAttribute("aria-current"),
    ).toBeNull();
    expect(within(nav).getByText(/ask/i).closest("a")).toBeNull();
    expect(within(nav).getByText(/S5, not built/)).toBeTruthy();
  });
});

describe("SplitTag", () => {
  it("always carries the split as text and the reason as a title", () => {
    render(<SplitTag split="heldout" reason="linked as heldout from README.md:133" />);
    const t = screen.getByText("Held-out");
    expect(t.className).toContain("tag-heldout");
    expect(t.getAttribute("title")).toContain("README.md:133");
  });
});

describe("SummaryCards", () => {
  it("shows the counts as written", () => {
    render(
      <SummaryCards
        cards={{
          results: 27547,
          incidents_own: 333,
          runs: 491,
          projects: 5,
          runs_by_split: { heldout: 69, dev: 39, unknown: 353, mixed: 13, practice: 0 },
        }}
      />,
    );
    expect(screen.getByText("27,547")).toBeTruthy();
    expect(screen.getByText("333")).toBeTruthy();
    expect(screen.getByText("69")).toBeTruthy();
    expect(screen.getByText("39")).toBeTruthy();
  });
});

describe("HeldoutBars", () => {
  it("draws one bar per held-out verdict with a / b and its source link, and states the coverage note", () => {
    render(
      <HeldoutBars
        note="only gurdy4 has them"
        verdicts={[
          { project: "gurdy4", run_id: 1, date: "2026-11-29", set: "Held-out v3", passed: 2, total: 3, source: src },
        ]}
      />,
    );
    expect(screen.getByText("2 / 3")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Held-out v3/ }).getAttribute("href")).toBe(src.url);
    expect(screen.getByText(/only gurdy4/)).toBeTruthy();
    expect(screen.getByRole("table", { name: /held-out verdicts/i })).toBeTruthy();
  });
});

describe("ActivityFeed", () => {
  it("lists events with their time", () => {
    render(
      <ActivityFeed
        now={new Date("2026-12-10T12:00:00Z")}
        events={[
          {
            time: "2026-12-10T11:55:00Z",
            job: 3,
            kind: "import",
            project: "gurdy4",
            trigger: "auto",
            text: "gurdy4: 3 new results, 1 new incident",
            numbers_checked: 10,
            numbers_ok: 10,
          },
        ]}
      />,
    );
    expect(screen.getByText("gurdy4: 3 new results, 1 new incident")).toBeTruthy();
    expect(screen.getByText(/5 min ago/)).toBeTruthy();
    expect(screen.getByText(/auto/)).toBeTruthy();
    expect(screen.getByText(/10 \/ 10 numbers checked/)).toBeTruthy();
  });
});

describe("ImportProgress", () => {
  it("shows phase, files and numbers checked of the running job", () => {
    render(
      <ImportProgress
        running={{
          id: 9,
          kind: "import",
          project: null,
          trigger: "auto",
          started: "2026-12-10T11:59:00Z",
          progress: { phase: "parsing", project: "gurdy3", files_done: 400, files_total: 1428, numbers_checked: 0 },
        }}
      />,
    );
    expect(screen.getByRole("status").textContent).toMatch(/gurdy3.*parsing.*400 \/ 1428 files/);
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("28");
  });
  it("renders nothing when no job runs", () => {
    const { container } = render(<ImportProgress running={null} />);
    expect(container.textContent).toBe("");
  });
});
