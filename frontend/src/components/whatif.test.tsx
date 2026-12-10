import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import WhatifEditor, { changedThresholds } from "./WhatifEditor";
import WhatifItems from "./WhatifItems";
import { WHATIF_LABEL, type WhatifOutput } from "@/lib/types";

const src = {
  project: "humanoid",
  path: "docs/results/data/teach1/mock_run3/result.json",
  line: null,
  commit: "349e3de",
  url: "/source/humanoid/x",
};
const base: WhatifOutput = {
  label: WHATIF_LABEL,
  adapter: "A3",
  family: "teach1",
  parity: { ok: true, failures: [] },
  verdict: { original: "FAIL", rescored: "FAIL" },
  thresholds: {
    saved_duration_range_s: {
      original: [1.6, 2.6],
      whatif: [1.6, 2.6],
      used: true,
    },
    reply_timeout_s: { original: 10, whatif: 10, used: false },
  },
  changed: {},
  unused_thresholds: ["reply_timeout_s"],
  items: [
    {
      key: "saved",
      status: "rescored",
      original: false,
      rescored: false,
      flipped: false,
      conds: [
        {
          value_path: "re:...",
          value: 2.7,
          cmp: "in",
          threshold: "saved_duration_range_s",
          original_threshold: [1.6, 2.6],
          whatif_threshold: [1.6, 2.6],
          original_ok: false,
          whatif_ok: false,
        },
      ],
    },
    {
      key: "listed",
      status: "fixed",
      original: true,
      rescored: true,
      flipped: false,
      conds: [],
      note: "kept",
    },
  ],
  run: { id: 7, title: "teach1", split: "dev" },
  source: src,
};

afterEach(() => vi.unstubAllGlobals());

describe("changedThresholds", () => {
  it("returns only edited values, parsed as JSON (ranges stay lists)", () => {
    expect(
      changedThresholds(base.thresholds, {
        saved_duration_range_s: "[1.6, 2.8]",
        reply_timeout_s: "10",
      }),
    ).toEqual({ saved_duration_range_s: [1.6, 2.8] });
    expect(() => changedThresholds(base.thresholds, { reply_timeout_s: "ten" })).toThrow(/reply_timeout_s/);
  });
});

describe("WhatifItems", () => {
  it("marks flipped items and shows the label in its caption", () => {
    const flipped = { ...base.items[0], rescored: true, flipped: true };
    render(<WhatifItems items={[flipped, base.items[1]]} />);
    const table = screen.getByRole("table");
    expect(within(table).getByText(WHATIF_LABEL, { exact: false })).toBeTruthy();
    expect(screen.getByText("FLIPPED")).toBeTruthy();
    expect(screen.getByText("kept")).toBeTruthy();
  });
});

describe("WhatifEditor", () => {
  it("always shows the banner, posts only the changed thresholds and shows the stored what-if", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 201,
      json: async () => ({
        ...base,
        id: 42,
        verdict: { original: "FAIL", rescored: "PASS" },
        items: [{ ...base.items[0], rescored: true, flipped: true }, base.items[1]],
      }),
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<WhatifEditor baseline={base} />);
    expect(screen.getAllByText(WHATIF_LABEL).length).toBeGreaterThan(0);
    fireEvent.change(screen.getByLabelText("saved_duration_range_s"), {
      target: { value: "[1.6, 2.8]" },
    });
    fireEvent.click(screen.getByRole("button", { name: /re-score/i }));
    await waitFor(() => expect(screen.getByText(/what-if #42/i)).toBeTruthy());
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body).toEqual({
      adapter: "A3",
      run_id: 7,
      thresholds: { saved_duration_range_s: [1.6, 2.8] },
    });
    expect(screen.getByRole("link", { name: /csv/i }).getAttribute("href")).toBe("/api/whatif/42/export.csv");
    expect(screen.getByText("FLIPPED")).toBeTruthy();
  });

  it("shows the API refusal (parity failed) instead of a result", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        json: async () => ({
          detail: "cannot re-score: parity failed at saved",
        }),
      }),
    );
    render(<WhatifEditor baseline={base} />);
    fireEvent.click(screen.getByRole("button", { name: /re-score/i }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("parity failed at saved"));
  });

  it("disables unused thresholds", () => {
    render(<WhatifEditor baseline={base} />);
    expect((screen.getByLabelText("reply_timeout_s") as HTMLInputElement).disabled).toBe(true);
  });
});
