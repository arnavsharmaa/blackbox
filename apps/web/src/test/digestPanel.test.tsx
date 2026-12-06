import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { FleetDigest } from "@blackbox/schemas";
import { DigestPanel } from "@/components/DigestPanel";

const digest: FleetDigest = {
  generated_at: "2026-12-06T10:00:00+00:00",
  window_days: 30,
  facility: null,
  total_incidents: 3,
  critical_incidents: 1,
  categories: [{ category: "persistent_obstacle", count: 2 }],
  triage: [
    { state: "open", count: 2 },
    { state: "investigating", count: 0 },
    { state: "resolved", count: 1 },
  ],
  resolution: { resolved: 1, mean_hours: 4.5, median_hours: 4.5 },
  failure_signatures: [],
  top_robots: [],
  markdown:
    "# BlackBox fleet digest — last 30 days\n\n- **3 incidents** (1 critical)\n",
};

describe("DigestPanel", () => {
  it("fetches only on demand and renders the markdown with a copy button", async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify(digest), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    render(<DigestPanel />);
    // Lazy: nothing fetched until asked.
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByText("Copy Markdown")).toBeNull();

    await user.selectOptions(
      screen.getByLabelText("Digest window"),
      "30",
    );
    await user.click(screen.getByRole("button", { name: "Generate" }));

    expect(
      await screen.findByText(/# BlackBox fleet digest — last 30 days/),
    ).toBeTruthy();
    expect(screen.getByText("Copy Markdown")).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Refresh" }),
    ).toBeTruthy();
    const url = String(fetchMock.mock.calls.at(0)?.at(0));
    expect(url).toContain("/api/digest?days=30");

    vi.unstubAllGlobals();
  });

  it("surfaces a fetch failure as an alert", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(null, { status: 500 })),
    );
    const user = userEvent.setup();

    render(<DigestPanel />);
    await user.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("alert")).toBeTruthy();

    vi.unstubAllGlobals();
  });
});
