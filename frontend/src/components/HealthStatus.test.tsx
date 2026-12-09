import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import HealthStatus, { type Health } from "./HealthStatus";

function mockFetch(body: Health | Error) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => (body instanceof Error ? Promise.reject(body) : Promise.resolve({ json: () => Promise.resolve(body) }))),
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("HealthStatus", () => {
  it("shows ok, DB server, pgvector and that all flags are off", async () => {
    mockFetch({
      status: "ok",
      db: { ok: true, server: "PostgreSQL 16.11", pgvector: "0.8.1" },
      flags: { importer: false, ask_rag: false },
    });
    render(<HealthStatus />);
    expect(await screen.findByText("ok")).toBeTruthy();
    expect(screen.getByText("PostgreSQL 16.11")).toBeTruthy();
    expect(screen.getByText("0.8.1")).toBeTruthy();
    expect(screen.getByText("none (2 flags, all off)")).toBeTruthy();
  });

  it("shows degraded when the DB is down", async () => {
    mockFetch({ status: "degraded", db: { ok: false, error: "OperationalError" }, flags: {} });
    render(<HealthStatus />);
    expect(await screen.findByText("degraded")).toBeTruthy();
    expect(screen.getByText("down (OperationalError)")).toBeTruthy();
  });

  it("shows unreachable when fetch fails", async () => {
    mockFetch(new Error("network down"));
    render(<HealthStatus />);
    expect(await screen.findByText("API unreachable: network down")).toBeTruthy();
  });
});
