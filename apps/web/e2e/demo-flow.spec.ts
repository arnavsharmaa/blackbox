import { expect, test } from "@playwright/test";

const PRIMARY = "INC-2026-0728-001";

test.describe("demo flow", () => {
  test("overview lists the seeded incidents with diagnoses", async ({
    page,
  }) => {
    await page.goto("/");
    // The failure and its successful baseline share a task name — expect both.
    await expect(
      page.getByRole("link", { name: "Deliver pallet to Loading Bay B" }),
    ).toHaveCount(2);
    await expect(
      page.getByRole("link", { name: "Return to charging dock" }),
    ).toBeVisible();
    // One diagnosis per rule across the four seeded incidents.
    const table = page.getByRole("table");
    await expect(table.getByText("Persistent obstacle")).toBeVisible();
    await expect(table.getByText("Localization failure")).toBeVisible();
    await expect(table.getByText("Controller oscillation")).toBeVisible();
    await expect(table.getByText("Sensor dropout")).toBeVisible();
  });

  test("overview filters narrow the table", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Robot").selectOption("W-104");
    await expect(
      page.getByRole("link", { name: "Deliver pallet to Loading Bay B" }).first(),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "Return to charging dock" }),
    ).toBeHidden();
  });

  test("replay plays, pauses at the failure moment, and stays synchronized", async ({
    page,
  }) => {
    await page.goto(`/incidents/${PRIMARY}`);
    await expect(page.getByText("Persistent obstacle").first()).toBeVisible();

    const slider = page.getByRole("slider", { name: "Replay position" });
    await expect(slider).toHaveValue("0");

    // Play at 4x: the clock advances in real time.
    await page.getByRole("button", { name: "4×" }).click();
    await page.getByRole("button", { name: "Play replay" }).click();
    await expect
      .poll(async () => Number(await slider.inputValue()), { timeout: 5000 })
      .toBeGreaterThan(1);
    await expect(
      page.getByRole("button", { name: "Pause replay" }),
    ).toBeVisible();

    // Jump straight to the failure moment (t=90 s).
    await page.getByRole("button", { name: "Jump to failure moment" }).click();
    await expect(slider).toHaveValue("90");
    await expect(page.getByText("01:30.0")).toBeVisible();
  });

  test("clicking evidence seeks the replay to its timestamp", async ({
    page,
  }) => {
    await page.goto(`/incidents/${PRIMARY}`);
    await page
      .getByRole("button", { name: /Jump to 31.0 seconds/ })
      .click();
    await expect(
      page.getByRole("slider", { name: "Replay position" }),
    ).toHaveValue("31");
  });

  test("timeline event selection populates the inspector", async ({
    page,
  }) => {
    await page.goto(`/incidents/${PRIMARY}`);
    await page
      .getByRole("button", {
        name: /Obstacle distance 0.52 m below safety threshold/,
      })
      .click();
    const inspector = page.locator("pre").first();
    await expect(inspector).toContainText('"threshold_m": 0.6');
  });

  test("report view renders the evidence-backed root cause", async ({
    page,
  }) => {
    await page.goto(`/incidents/${PRIMARY}/report`);
    await expect(
      page.getByText(/Root cause: Persistent obstacle blockage/),
    ).toBeVisible();
    await expect(
      page.getByText(/consecutive zero-velocity commands/).first(),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Copy Markdown" }),
    ).toBeVisible();
  });

  test("github issue preview builds a complete issue with prefill URL", async ({
    page,
  }) => {
    await page.goto(`/incidents/${PRIMARY}/issue`);
    await expect(
      page.getByRole("heading", { name: /Persistent obstacle blockage/ }),
    ).toBeVisible();
    await expect(page.getByText("## Steps to reproduce")).toBeVisible();

    await page
      .getByPlaceholder("acme/warehouse-robots")
      .fill("acme/warehouse-robots");
    await page.getByRole("button", { name: "Update URL" }).click();
    const prefill = page.getByRole("link", { name: /Open prefilled issue/ });
    await expect(prefill).toHaveAttribute(
      "href",
      /github\.com\/acme\/warehouse-robots\/issues\/new/,
    );
  });
});

test.describe("fleet features", () => {
  test("analytics page shows fleet aggregates", async ({ page }) => {
    await page.goto("/analytics");
    await expect(
      page.getByRole("heading", { name: "Fleet analytics" }),
    ).toBeVisible();
    await expect(page.getByText("Blockage hotspots")).toBeVisible();
    // The seeded persistent-obstacle incident is a hotspot linking to itself.
    await expect(
      page.getByRole("link", { name: PRIMARY }),
    ).toBeVisible();
  });

  test("diff page finds the divergence and deep-links the replay", async ({
    page,
  }) => {
    await page.goto(`/incidents/${PRIMARY}/diff`);
    await expect(
      page.getByRole("heading", { name: "Incident comparison" }),
    ).toBeVisible();
    // The successful same-task run is preselected as the baseline.
    await expect(page.getByLabel("Baseline")).toHaveValue(
      "INC-2026-0721-BASE",
    );
    // Clearance diverges at t=20 when the failed run's lidar sees the pallet.
    await expect(page.getByText("First divergence")).toBeVisible();
    await expect(page.getByText("20.0 s").first()).toBeVisible();
    await expect(page.getByText(/only here/i).first()).toBeVisible();

    // The callout deep-links into the replay at the divergence moment.
    await page
      .getByRole("link", { name: /Open the replay at that moment/ })
      .click();
    await expect(
      page.getByRole("slider", { name: "Replay position" }),
    ).toHaveValue("20");
  });

  test("confirming a diagnosis feeds the calibration table", async ({
    page,
  }) => {
    await page.goto(`/incidents/${PRIMARY}`);
    await page.getByRole("button", { name: /Confirm/ }).click();
    await expect(page.getByText(/Confirmed by an engineer/)).toBeVisible();

    await page.goto("/analytics");
    await expect(page.getByText("Diagnosis calibration")).toBeVisible();
    const calibrationRow = page
      .getByRole("row")
      .filter({ hasText: "Persistent obstacle" })
      .filter({ hasText: "100%" });
    await expect(calibrationRow.first()).toBeVisible();
  });

  test("search narrows the incident table", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Search incidents").fill("charging dock");
    await expect(
      page.getByRole("link", { name: "Return to charging dock" }),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "Transfer tote to Outbound Staging" }),
    ).toBeHidden();
  });

  test("overview filters are shareable URLs", async ({ page }) => {
    await page.goto("/?robot_id=W-104");
    await expect(page.getByLabel("Robot")).toHaveValue("W-104");
    await expect(
      page.getByRole("link", { name: "Return to charging dock" }),
    ).toBeHidden();
    // Changing a filter mirrors back into the URL.
    await page.getByLabel("Severity").selectOption("critical");
    await expect(page).toHaveURL(/robot_id=W-104/);
    await expect(page).toHaveURL(/severity=critical/);
  });

  test("an engineer can confirm a diagnosis", async ({ page }) => {
    await page.goto(`/incidents/${PRIMARY}`);
    const confirm = page.getByRole("button", { name: /Confirm/ });
    const change = page.getByRole("button", { name: "Change verdict" });
    // Wait for the card to settle, then reset a verdict left by a
    // previous local run (CI reseeds clean).
    await expect(confirm.or(change)).toBeVisible();
    if (await change.isVisible()) {
      await change.click();
    }
    await confirm.click();
    await expect(page.getByText("Confirmed by an engineer")).toBeVisible();
  });

  test("repeat failures surface the prior-occurrence panel", async ({
    page,
    request,
  }) => {
    const api = "http://localhost:8000";
    const detail = await (
      await request.get(`${api}/api/incidents/${PRIMARY}`)
    ).json();
    const repeat = structuredClone(detail.incident);
    repeat.id = "INC-E2E-REPEAT";
    repeat.robot_id = "W-E2E";
    const upload = await request.post(`${api}/api/incidents/upload`, {
      multipart: {
        file: {
          name: "repeat.json",
          mimeType: "application/json",
          buffer: Buffer.from(JSON.stringify(repeat)),
        },
      },
    });
    expect(upload.status()).toBe(201);
    try {
      await page.goto(`/incidents/${PRIMARY}`);
      await expect(page.getByText("This happened before")).toBeVisible();
      await expect(
        page.getByRole("link", { name: "INC-E2E-REPEAT" }),
      ).toBeVisible();
    } finally {
      await request.delete(`${api}/api/incidents/INC-E2E-REPEAT`);
    }
  });

  test("robots page links through to a filtered overview", async ({
    page,
  }) => {
    await page.goto("/robots");
    await page.getByRole("link", { name: "W-104" }).click();
    await expect(page.getByLabel("Robot")).toHaveValue("W-104");
    await expect(
      page.getByRole("link", { name: "Return to charging dock" }),
    ).toBeHidden();
  });

  test("investigation notes persist on the incident", async ({
    page,
    request,
  }) => {
    await page.goto(`/incidents/${PRIMARY}`);
    await page
      .getByLabel("New note")
      .fill("e2e: operator confirmed the pallet was moved.");
    await page.getByRole("button", { name: "Add note" }).click();
    await expect(
      page.getByText("e2e: operator confirmed the pallet was moved."),
    ).toBeVisible();

    // Survives a reload — it's stored, not local state.
    await page.reload();
    await expect(
      page.getByText("e2e: operator confirmed the pallet was moved."),
    ).toBeVisible();

    // Clean up for idempotent local reruns.
    const api = "http://localhost:8000";
    const notes = await (
      await request.get(`${api}/api/incidents/${PRIMARY}/notes`)
    ).json();
    for (const note of notes) {
      if (String(note.text).startsWith("e2e:")) {
        await request.delete(
          `${api}/api/incidents/${PRIMARY}/notes/${note.id}`,
        );
      }
    }
  });

  test("triage moves an incident and the overview filter finds it", async ({
    page,
  }) => {
    await page.goto(`/incidents/${PRIMARY}`);
    await page.getByRole("button", { name: "Investigating" }).click();
    await expect(
      page.getByRole("button", { name: "Investigating" }),
    ).toHaveAttribute("aria-pressed", "true");
    // The transition is server-timestamped and shown immediately.
    await expect(page.getByText(/Investigating since/)).toBeVisible();

    await page.goto("/?triage=investigating");
    await expect(
      page.getByRole("link", { name: "Deliver pallet to Loading Bay B" }),
    ).toBeVisible();
    await expect(
      page.getByRole("table").getByText("Investigating"),
    ).toBeVisible();

    // Resolving feeds the time-to-resolution analytics.
    await page.goto(`/incidents/${PRIMARY}`);
    await page.getByRole("button", { name: "Resolved" }).click();
    await expect(page.getByText(/Resolved since/)).toBeVisible();
    await page.goto("/analytics");
    await expect(page.getByText("Mean time to resolve")).toBeVisible();
    await expect(page.getByText(/1 resolved · median/)).toBeVisible();

    // Reset for idempotent local reruns (CI reseeds clean).
    await page.goto(`/incidents/${PRIMARY}`);
    await page.getByRole("button", { name: "Open", exact: true }).click();
    await expect(
      page.getByRole("button", { name: "Open", exact: true }),
    ).toHaveAttribute("aria-pressed", "true");
  });

  test("rules page documents the loaded diagnosis rules", async ({
    page,
  }) => {
    await page.goto("/rules");
    await expect(
      page.getByRole("heading", { name: "Analysis rules" }),
    ).toBeVisible();
    // All four built-ins render with their importable sources.
    for (const rule of [
      "rule_persistent_obstacle",
      "rule_localization_failure",
      "rule_controller_oscillation",
      "rule_sensor_dropout",
    ]) {
      await expect(
        page.getByText(`blackbox_api.analysis.rules:${rule}`),
      ).toBeVisible();
    }
    // Each rule deep-links to the incidents it diagnosed.
    await page
      .getByRole("link", { name: "Incidents with this diagnosis →" })
      .first()
      .click();
    await expect(page).toHaveURL(/failure_category=persistent_obstacle/);
    await expect(
      page.getByRole("link", { name: "Deliver pallet to Loading Bay B" }),
    ).toBeVisible();
  });

  test("near misses surface successful runs that almost failed", async ({
    page,
    request,
  }) => {
    const api = "http://localhost:8000";
    // The seeded fleet's only success is clean: the panel explains the scan.
    await page.goto("/analytics");
    await expect(
      page.getByText(/No close calls — 1 successful run stayed clear/),
    ).toBeVisible();

    // Craft a near miss from the clean baseline: dip the clearance under
    // the safety threshold and fire a recovery on the still-successful run.
    const detail = await (
      await request.get(`${api}/api/incidents/INC-2026-0721-BASE`)
    ).json();
    const miss = structuredClone(detail.incident);
    miss.id = "INC-E2E-NEARMISS";
    miss.robot_id = "W-E2E";
    for (const series of miss.telemetry) {
      if (series.channel !== "obstacle_distance") continue;
      for (const sample of series.samples) {
        if (sample.t >= 20 && sample.t <= 24) sample.value = 0.42;
      }
    }
    const start = new Date(miss.start_time).getTime();
    miss.events.push(
      {
        timestamp: new Date(start + 30_000).toISOString(),
        event_type: "recovery_started",
        subsystem: "navigation",
        severity: "warning",
        message: "spin recovery started",
        payload: { behavior: "spin" },
        correlation_id: null,
        evidence_tags: [],
      },
      {
        timestamp: new Date(start + 33_000).toISOString(),
        event_type: "recovery_completed",
        subsystem: "navigation",
        severity: "warning",
        message: "spin recovery completed",
        payload: { behavior: "spin", success: true },
        correlation_id: null,
        evidence_tags: [],
      },
    );
    const upload = await request.post(`${api}/api/incidents/upload`, {
      multipart: {
        file: {
          name: "near-miss.json",
          mimeType: "application/json",
          buffer: Buffer.from(JSON.stringify(miss)),
        },
      },
    });
    expect(upload.status()).toBe(201);

    try {
      await page.goto("/analytics");
      const panel = page.getByText("Near misses").locator("..").locator("..");
      await expect(panel.getByText("Close clearance")).toBeVisible();
      await expect(panel.getByText("Recovery fired")).toBeVisible();
      // One near miss is a single: no recurring-cluster callout yet.
      await expect(panel.getByText("Recurring close calls")).toBeHidden();

      // A second run tripping the same signals at the same spot clusters.
      const repeat = structuredClone(miss);
      repeat.id = "INC-E2E-NEARMISS-2";
      repeat.robot_id = "W-E2E2";
      const second = await request.post(`${api}/api/incidents/upload`, {
        multipart: {
          file: {
            name: "near-miss-2.json",
            mimeType: "application/json",
            buffer: Buffer.from(JSON.stringify(repeat)),
          },
        },
      });
      expect(second.status()).toBe(201);
      await page.goto("/analytics");
      await expect(panel.getByText("Recurring close calls")).toBeVisible();
      await expect(panel.getByText("Close clearance ×2")).toBeVisible();

      // The signal deep-links the replay at the moment of the close call.
      await panel
        .getByRole("link", { name: /watch at 00:20.0/ })
        .first()
        .click();
      await expect(
        page.getByRole("slider", { name: "Replay position" }),
      ).toHaveValue("20");
    } finally {
      await request.delete(`${api}/api/incidents/INC-E2E-NEARMISS`);
      await request.delete(`${api}/api/incidents/INC-E2E-NEARMISS-2`);
    }
  });

  test("the analytics page generates a pasteable fleet digest", async ({
    page,
  }) => {
    await page.goto("/analytics");
    await expect(page.getByText("Fleet digest")).toBeVisible();
    // Lazy: no markdown until asked.
    await expect(page.getByText("Copy Markdown")).toBeHidden();

    await page.getByLabel("Digest window").selectOption("365");
    await page.getByRole("button", { name: "Generate" }).click();
    await expect(
      page.getByText(/# BlackBox fleet digest — last 365 days/),
    ).toBeVisible();
    // The seeded fleet is in the window, so the digest carries real numbers.
    await expect(page.getByText(/\*\*5 incidents\*\*/)).toBeVisible();
    await expect(page.getByText("Copy Markdown")).toBeVisible();
    await expect(page.getByRole("button", { name: "Refresh" })).toBeVisible();
  });

  test("upload page rejects malformed json with field errors", async ({
    page,
  }) => {
    await page.goto("/upload");
    await page.getByLabel(/Incident file/).setInputFiles({
      name: "bad.json",
      mimeType: "application/json",
      buffer: Buffer.from("{not valid json"),
    });
    await page.getByRole("button", { name: "Upload and analyze" }).click();
    // Scope to our alert: Next.js's route announcer also has role="alert".
    await expect(
      page.getByRole("alert").filter({ hasText: /not valid JSON/ }),
    ).toBeVisible();
  });
});
