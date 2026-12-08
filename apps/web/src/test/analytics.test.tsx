import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnalyticsResponse } from "@blackbox/schemas";
import AnalyticsPage from "@/app/analytics/page";

const analytics: AnalyticsResponse = {
  total_incidents: 4,
  critical_incidents: 1,
  total_recovery_attempts: 4,
  categories: [
    { category: "persistent_obstacle", count: 1 },
    { category: "localization_failure", count: 1 },
  ],
  outcomes: [
    { outcome: "failed", count: 2 },
    { outcome: "timed_out", count: 1 },
  ],
  triage: [
    { state: "open", count: 2 },
    { state: "investigating", count: 1 },
    { state: "resolved", count: 1 },
  ],
  resolution: { resolved: 1, mean_hours: 6.5, median_hours: 6.5 },
  by_robot: [
    {
      robot_id: "W-104",
      robot_model: "Fetchbot AMR-600",
      incidents: 1,
      critical: 1,
      recovery_attempts: 3,
      top_category: "persistent_obstacle",
      last_incident: "2026-07-28",
    },
    {
      robot_id: "W-087",
      robot_model: "Fetchbot AMR-600",
      incidents: 1,
      critical: 0,
      recovery_attempts: 1,
      top_category: "localization_failure",
      last_incident: "2026-07-29",
    },
  ],
  by_software_version: [
    {
      software_version: "nav-stack 2.14.1",
      incidents: 4,
      categories: [{ category: "persistent_obstacle", count: 1 }],
    },
  ],
  blockage_hotspots: [
    {
      facility: "Warehouse 3 — Fremont",
      x: 13.5,
      y: 5.5,
      count: 2,
      incident_ids: ["INC-2026-0728-001", "INC-2026-0802-007"],
    },
  ],
  daily: [
    { date: "2026-07-28", category: "persistent_obstacle", count: 1 },
    { date: "2026-07-29", category: "localization_failure", count: 1 },
  ],
  calibration: [
    {
      category: "persistent_obstacle",
      reviewed: 4,
      confirmed: 3,
      precision: 0.75,
      corrected_to: [{ category: "sensor_dropout", count: 1 }],
    },
  ],
  failure_signatures: [
    {
      task_name: "Deliver pallet to Loading Bay B",
      category: "persistent_obstacle",
      count: 3,
      robot_ids: ["W-104", "W-207"],
      facilities: ["Warehouse 3 — Fremont"],
      last_seen: "2026-08-04",
    },
  ],
};

function stubFetch(body: AnalyticsResponse) {
  // The page also mounts the near-miss panel, which fetches its own
  // endpoint — answer it with an empty scan so this suite stays about
  // the analytics payload.
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const payload = String(input).includes("/api/near-misses")
        ? { scanned: 0, near_misses: [], clusters: [] }
        : body;
      return new Response(JSON.stringify(payload), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}

describe("analytics page", () => {
  beforeEach(() => {
    stubFetch(analytics);
  });

  it("renders fleet stats, robot table, and version breakdown", async () => {
    render(<AnalyticsPage />);
    expect(await screen.findByText("Fleet analytics")).toBeTruthy();
    expect(screen.getByText("Total incidents")).toBeTruthy();
    // Triage backlog: 2 open + 1 investigating from the fixture.
    expect(screen.getByText("Unresolved")).toBeTruthy();
    expect(screen.getByText("2 open · 1 investigating")).toBeTruthy();
    // Resolution speed from the fixture's resolution block.
    expect(screen.getByText("Mean time to resolve")).toBeTruthy();
    expect(screen.getByText("6.5 h")).toBeTruthy();
    expect(screen.getByText("1 resolved · median 6.5 h")).toBeTruthy();
    expect(screen.getByText("W-104")).toBeTruthy();
    expect(screen.getByText("W-087")).toBeTruthy();
    expect(screen.getByText("nav-stack 2.14.1")).toBeTruthy();
    expect(
      screen.getByText("Persistent obstacle ×1", { exact: false }),
    ).toBeTruthy();
  });

  it("lists blockage hotspots with incident links", async () => {
    render(<AnalyticsPage />);
    expect(await screen.findByText(/\(13\.5, 5\.5\) m/)).toBeTruthy();
    expect(screen.getByText("×2")).toBeTruthy();
    const link = screen.getByRole("link", { name: "INC-2026-0728-001" });
    expect(link.getAttribute("href")).toBe("/incidents/INC-2026-0728-001");
  });

  it("shows an empty state when there are no incidents", async () => {
    stubFetch({
      ...analytics,
      total_incidents: 0,
      by_robot: [],
      blockage_hotspots: [],
      daily: [],
      calibration: [],
    });
    render(<AnalyticsPage />);
    expect(
      await screen.findByText("No incidents recorded yet"),
    ).toBeTruthy();
  });

  it("shows measured diagnosis precision from verdicts", async () => {
    render(<AnalyticsPage />);
    expect(await screen.findByText("Diagnosis calibration")).toBeTruthy();
    expect(screen.getByText("75%")).toBeTruthy();
    expect(screen.getByText("Sensor dropout ×1")).toBeTruthy();
  });

  it("lists recurring failure signatures", async () => {
    render(<AnalyticsPage />);
    expect(await screen.findByText("Recurring failures")).toBeTruthy();
    expect(screen.getByText("×3")).toBeTruthy();
    expect(screen.getByText("W-104, W-207")).toBeTruthy();
    expect(screen.getByText("2026-08-04")).toBeTruthy();
  });

  it("shows a one-off note when nothing recurs", async () => {
    stubFetch({ ...analytics, failure_signatures: [] });
    render(<AnalyticsPage />);
    expect(
      await screen.findByText(/every diagnosed failure so\s*far is a one-off/),
    ).toBeTruthy();
  });

  it("prompts for verdicts when none exist yet", async () => {
    stubFetch({ ...analytics, calibration: [] });
    render(<AnalyticsPage />);
    expect(
      await screen.findByText(/No engineer verdicts yet/),
    ).toBeTruthy();
  });
});

describe("analytics date window", () => {
  it("passes the selected range to the API and can reset", async () => {
    const fetchMock = vi.fn<(input: RequestInfo | URL) => Promise<Response>>(
      async (input) =>
        new Response(
          JSON.stringify(
            String(input).includes("/api/near-misses")
              ? { scanned: 0, near_misses: [], clusters: [] }
              : analytics,
          ),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<AnalyticsPage />);
    await screen.findByText("Fleet analytics");
    const analyticsUrls = () =>
      fetchMock.mock.calls
        .map((call) => String(call[0]))
        .filter((u) => u.includes("/api/analytics"));
    expect(analyticsUrls()[0]).not.toContain("start_after");

    fireEvent.change(screen.getByLabelText("From"), {
      target: { value: "2026-07-29" },
    });
    await waitFor(() => {
      expect(
        analyticsUrls().some((u) => u.includes("start_after=2026-07-29")),
      ).toBe(true);
    });

    fireEvent.change(screen.getByLabelText("To"), {
      target: { value: "2026-07-30" },
    });
    await waitFor(() => {
      expect(
        analyticsUrls().some((u) =>
          u.includes("start_before=2026-07-30T23%3A59%3A59"),
        ),
      ).toBe(true);
    });

    await user.click(screen.getByRole("button", { name: "All time" }));
    await waitFor(() => {
      expect(analyticsUrls().at(-1)).not.toContain("start_after");
    });
  });
});
