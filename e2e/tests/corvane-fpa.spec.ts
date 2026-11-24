import { test, expect, type Page } from "@playwright/test";
import { noHorizontalScroll, watchErrors } from "./helpers";

/* Corvane Energy Group (fictional), the Budgeting & FP&A demo: All dashboards and the seven FP&A dashboards render in
   the platform's dashboard layout (owner, 18 Nov 2026) as the CFO — title, the KPI row, ✦ Analyse on the cards, every
   tile read (no "could not be read"), no failed API call, no page sideways scroll at 1440 and 390 px. */

const DASHBOARDS: [string, string][] = [
  ["fpa-executive", "Executive Overview"],
  ["fpa-performance", "Performance & Variance"],
  ["fpa-forecast", "Forecast & Outlook"],
  ["fpa-scenarios", "Scenario Planning"],
  ["fpa-budget-control", "Budget Control"],
  ["fpa-cycle", "Cycle & Process Control"],
  ["fpa-data", "Data & Configuration"],
];

/* the dashboards with a fixed period name their own window under the title instead of the compared period (20 Nov
   2026, PackDashboard: `window_label` in modules/budgeting_fpa/dashboards/*.yaml) */
const WINDOW: Record<string, string> = {
  "fpa-forecast":
    "The fiscal year · actuals for the closed months, the forecast for the open months",
  "fpa-scenarios":
    "What-if on one fiscal year · drivers as of the last month loaded · never changes an official version",
  "fpa-budget-control":
    "The budget year to the last month loaded · opex and capex budget codes · open commitments today",
  "fpa-cycle":
    "Processes as they stand today · overdue = an open step past its due date",
  "fpa-data":
    "Loads of the last 31 days · the mapping rules as they stand today",
};

test.use({ storageState: { cookies: [], origins: [] } });

async function asCorvaneCfo(page: Page) {
  await page.goto("/login");
  const status = await page.evaluate(
    async (k) =>
      (
        await fetch("/api/dev-login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ key: k }),
        })
      ).status,
    "cvn_cfo",
  );
  expect(status).toBeLessThan(300);
}

test("All dashboards lists the seven FP&A dashboards for the Corvane CFO", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await asCorvaneCfo(page);
  await page.goto("/dashboards");
  await expect(
    page.getByRole("heading", { name: /all dashboards/i }),
  ).toBeVisible();
  for (const [, title] of DASHBOARDS)
    await expect(page.getByText(title, { exact: true }).first()).toBeVisible();
  // owner, 19 Nov 2026: three cards across on a desktop, each figure against last year and the forecast, read from
  // the KPI tile alone (tiles=kpis), the change coloured by whether it is good news
  const kpis = await page.evaluate(async () =>
    (
      await fetch("/api/packs/dashboards/fpa-executive?period=ytd&tiles=kpis")
    ).json(),
  );
  expect(kpis.tiles.map((t: { id: string }) => t.id)).toEqual(["kpis"]);
  const ebitda = kpis.tiles[0].rows.find(
    (r: { label: string }) => r.label === "EBITDA",
  );
  expect(typeof ebitda.prev).toBe("number");
  expect(typeof ebitda.fcst).toBe("number");
  // the forecast comparison names the forecast version it is against (fcst_vs, e.g. "LE-09 (published)"), plain
  // "forecast" only when the row names none
  const exec = page
    .getByRole("link", { name: /Executive Overview/ })
    .filter({ hasText: "Open dashboard" });
  await expect(exec).toContainText("vs last year");
  await expect(exec).toContainText(`vs ${ebitda.fcst_vs || "forecast"}`);
  const tops = await page
    .getByRole("link", { name: /Open dashboard/ })
    .evaluateAll((els) =>
      els.slice(0, 3).map((e) => Math.round(e.getBoundingClientRect().top)),
    );
  expect(new Set(tops).size).toBe(1);
  expect(errors).toEqual([]);
});

for (const [id, title] of DASHBOARDS)
  test(`Corvane ${title}: KPI row, Analyse on the cards, every tile read, no sideways scroll`, async ({
    page,
  }) => {
    const errors = watchErrors(page);
    await asCorvaneCfo(page);
    for (const [w, h] of [
      [1440, 900],
      [390, 844],
    ] as const) {
      await page.setViewportSize({ width: w, height: h });
      await page.goto(`/dashboards/${id}`);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(
        new RegExp(title.replace(/[&]/g, "."), "i"),
      );
      // Scenario Planning has no KPI row above its planner (the owner's photo, 19 Nov 2026)
      if (id !== "fpa-scenarios") {
        await expect(page.locator('[class*="__kpiVal"]').first()).toBeVisible({
          timeout: 30_000,
        });
        await page.waitForLoadState("networkidle");
        expect(
          await page.locator('[class*="__kpiVal"]').count(),
        ).toBeGreaterThanOrEqual(3);
      }
      // under the title (CLAUDE.md hard rule 2): a dashboard with a fixed period names its own window, the others the
      // compared period, year to date against the same months a year ago; never both
      if (WINDOW[id]) {
        await expect(page.getByLabel("Window")).toHaveText(WINDOW[id]);
        await expect(page.getByLabel("Compared period")).toHaveCount(0);
      } else
        await expect(page.getByLabel("Compared period")).toHaveText(
          "1 Jan – 31 Oct 2026 vs 1 Jan – 31 Oct 2025",
        );
      if (id === "fpa-scenarios") {
        // the planner (19 Nov 2026, the owner's photo): a what-if on a year, the named scenarios with baseline, worst
        // and best case; its chart must draw in this layout too (before 18 Nov 2026 a band filled black)
        await expect(
          page.getByRole("heading", { name: /What-if on FY/ }),
        ).toBeVisible({ timeout: 60_000 });
        await expect(
          page.getByRole("radiogroup", { name: "Scenario" }).getByRole("radio"),
        ).toHaveCount(9);
        const black = await page
          .locator("svg path, svg polygon")
          .evaluateAll(
            (els) =>
              els.filter(
                (e) =>
                  getComputedStyle(e).fill === "rgb(0, 0, 0)" &&
                  (e as SVGGraphicsElement).getBBox().width > 20,
              ).length,
          );
        expect(black, "chart areas filled black").toBe(0);
      } else
        // Forecast & Outlook is one block per metric (19 Nov 2026); the other dashboards keep their card grid
        expect(
          await page.getByRole("button", { name: /Analyse/ }).count(),
        ).toBeGreaterThanOrEqual(id === "fpa-forecast" ? 1 : 3);
      await expect(
        page.getByText(/could not be read|not on the dashboard|Request failed/),
      ).toHaveCount(0);
      await noHorizontalScroll(page);
    }
    expect(errors).toEqual([]);
  });
