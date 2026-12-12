import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AskBox, { answerParts } from "./AskBox";
import type { AskResponse, AskSource } from "@/lib/types";

const s1: AskSource = {
  id: "S1",
  chunk_id: 7,
  project: "gurdy4",
  path: "docs/results/claw_v3.md",
  line_start: 13,
  line_end: 15,
  heading: "Held-out v3",
  text: "Held-out v3: 2 / 3 PASS",
  kind: "md",
  split: "heldout",
  commit: "bcc7e15aaaa",
  also_in: [],
  score: 0.03,
};
const ok: AskResponse = {
  question: "q",
  found: true,
  answer: "2 / 3 held-out tries passed [S1].",
  reason: null,
  cited: [s1],
  sources: [s1],
  guard: { ok: true, retried: true, violations: [] },
  retrieval: { top_bm25: 20.6, top_cosine: 0.77, projects: ["gurdy4"] },
  model: "qwen2.5:7b",
  prompt_version: "ask-v1",
  latency_s: 41.2,
  llm_s: 40.1,
  cached: false,
};

function mockFetch(status: number, body: unknown) {
  const f = vi
    .fn()
    .mockResolvedValue({ status, ok: status < 400, json: async () => body });
  vi.stubGlobal("fetch", f);
  return f;
}

async function ask(q = "How many held-out v3 tries passed?") {
  fireEvent.change(screen.getByLabelText(/question/i), {
    target: { value: q },
  });
  fireEvent.click(screen.getByRole("button", { name: /ask/i }));
}

afterEach(() => vi.unstubAllGlobals());

describe("answerParts", () => {
  it("turns [S1] markers into citation parts", () => {
    expect(answerParts("a [S1][S2]. b")).toEqual([
      "a ",
      { cite: "S1" },
      { cite: "S2" },
      ". b",
    ]);
  });
});

describe("AskBox", () => {
  it("shows the answer with citation links to the source viewer, split tag, guard and latency", async () => {
    const f = mockFetch(200, ok);
    render(<AskBox />);
    await ask();
    await screen.findByText(/held-out tries passed/);
    expect(f).toHaveBeenCalledWith(
      "/api/ask",
      expect.objectContaining({ method: "POST" }),
    );
    const answer = screen.getByRole("region", { name: /answer/i });
    const link = within(answer).getByRole("link", { name: "S1" });
    expect(link.getAttribute("href")).toBe(
      "/source/gurdy4/docs/results/claw_v3.md?commit=bcc7e15aaaa#L13",
    );
    const cited = screen.getByRole("list", { name: /cited sources/i });
    expect(within(cited).getByText(/claw_v3\.md:13-15/)).toBeTruthy();
    expect(within(cited).getByText("Held-out").className).toContain("tag-heldout");
    expect(
      screen.getByText(/number check passed after one retry/i),
    ).toBeTruthy();
    expect(screen.getByText(/41\.2 s/)).toBeTruthy();
  });

  it("says not found in the sources and why", async () => {
    mockFetch(200, {
      ...ok,
      found: false,
      answer: "not found in the sources",
      reason: "guard",
      cited: [],
      guard: {
        ok: false,
        retried: true,
        violations: ["'3/3' is not in the cited source(s) S1: 'x'"],
      },
    });
    render(<AskBox />);
    await ask();
    expect(await screen.findByText("not found in the sources")).toBeTruthy();
    expect(screen.getByText(/numbers not in the sources/i)).toBeTruthy();
    expect(screen.getByText(/'3\/3' is not in the cited source/)).toBeTruthy();
  });

  it("shows GPU busy with the holder instead of waiting", async () => {
    mockFetch(503, {
      found: false,
      error: "gpu_busy",
      message: "GPU busy (held by humanoid:train (pid 9, since 10:00))",
      answer: null,
      reason: "error",
    });
    render(<AskBox />);
    await ask();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/GPU busy \(held by humanoid:train/);
  });

  it("does not send an empty question", () => {
    const f = mockFetch(200, ok);
    render(<AskBox />);
    fireEvent.click(screen.getByRole("button", { name: /ask/i }));
    expect(f).not.toHaveBeenCalled();
  });
});
