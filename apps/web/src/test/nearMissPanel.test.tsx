import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import type { NearMissResponse } from "@blackbox/schemas";
import { NearMissPanel } from "@/components/NearMissPanel";

const populated: NearMissResponse = {
  scanned: 3,
  near_misses: [
    {
      incident_id: "INC-NM-1",
      robot_id: "W-777",
      task_name: "Deliver pallet to Loading Bay B",
      facility: "Warehouse 3 — Fremont",
      start_time: "2026-12-01T08:00:00+00:00",
      duration_s: 118.0,
      software_version: "nav-stack 2.14.1",
      signals: [
        {
          signal: "close_clearance",
          t: 20,
          detail:
            "clearance dipped to 0.42 m, under the 0.60 m safety threshold",
        },
        {
          signal: "recovery_on_success",
          t: 30,
          detail: "1 recovery behavior fired (spin) on a run that completed",
        },
      ],
    },
  ],
  clusters: [
    {
      facility: "Warehouse 3 — Fremont",
      signal: "close_clearance",
      x: 12,
      y: 5,
      count: 2,
      incident_ids: ["INC-NM-1", "INC-NM-0"],
    },
  ],
};

function stubFetch(body: unknown, status = 200) {
  const fetchMock = vi.fn(
    async () =>
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("NearMissPanel", () => {
  it("renders signals with replay deep-links", async () => {
    const fetchMock = stubFetch(populated);
    render(<NearMissPanel />);

    expect(
      await screen.findByRole("link", {
        name: "Deliver pallet to Loading Bay B",
      }),
    ).toBeTruthy();
    expect(screen.getByText("Close clearance")).toBeTruthy();
    expect(screen.getByText("Recovery fired")).toBeTruthy();
    expect(screen.getByText(/dipped to 0.42 m/)).toBeTruthy();

    const watch = screen.getByRole("link", { name: /watch at 00:20.0/ });
    expect(watch.getAttribute("href")).toBe("/incidents/INC-NM-1?t=20");

    // The recurring cluster leads the panel with both runs linked.
    expect(screen.getByText("Recurring close calls")).toBeTruthy();
    expect(screen.getByText("Close clearance ×2")).toBeTruthy();
    expect(screen.getByText(/\(12\.0, 5\.0\) m/)).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "INC-NM-0" }).getAttribute("href"),
    ).toBe("/incidents/INC-NM-0");
    const url = String(fetchMock.mock.calls.at(0)?.at(0));
    expect(url).toContain("/api/near-misses");

    vi.unstubAllGlobals();
  });

  it("explains an empty scan", async () => {
    stubFetch({
      scanned: 4,
      near_misses: [],
      clusters: [],
    } satisfies NearMissResponse);
    render(<NearMissPanel />);

    expect(
      await screen.findByText(
        /No close calls — 4 successful runs stayed clear/,
      ),
    ).toBeTruthy();

    vi.unstubAllGlobals();
  });

  it("surfaces a fetch failure as an alert", async () => {
    stubFetch(null, 500);
    render(<NearMissPanel />);
    expect(await screen.findByRole("alert")).toBeTruthy();

    vi.unstubAllGlobals();
  });
});
