import { test, expect } from "@playwright/test";

/* Scenario Planning as the owner's photo of the earlier build (19 Nov 2026): a what-if on a fiscal year; the drivers
   follow the metric planned; the chosen metric opens into its chart with the up and down scenario; segments and
   regions narrow the scope; a named scenario and a slider move the working forecast. Signed in as the Corvane CFO. */

test.use({ storageState: { cookies: [], origins: [] } });

test("the drivers follow the metric, and the scenarios move the year", async ({
  page,
}) => {
  test.setTimeout(240_000);
  await page.goto("/login");
  const s = await page.evaluate(
    async () =>
      (
        await fetch("/api/dev-login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ key: "cvn_cfo" }),
        })
      ).status,
  );
  expect(s).toBe(200);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/dashboards/fpa-scenarios");
  await expect(
    page.getByRole("heading", { name: /What-if on FY/ }),
  ).toBeVisible({ timeout: 60_000 });
  const table = page.getByRole("region", { name: "P&L variances" });
  for (const line of [
    "Net revenue",
    "Operating costs",
    "EBITDA",
    "Operating cash flow",
  ])
    await expect(
      table.getByRole("rowheader", { name: new RegExp(`^${line}`) }),
    ).toBeVisible();
  // the year's figures outside the P&L, in their own unit (owner, 19 Nov 2026)
  for (const line of [/^Production volume \(kboe\/d\)/, /^Capex \(USD m\)/])
    await expect(table.getByRole("rowheader", { name: line })).toBeVisible();
  const panel = page.getByRole("complementary", { name: "What-if drivers" });
  // EBITDA: price, volume and cost drivers
  await expect(panel.getByRole("slider", { name: /^Brent/ })).toBeVisible();
  await expect(
    panel.getByRole("slider", { name: /^Cost inflation/ }),
  ).toBeVisible();
  // operating costs: cost drivers only
  await page
    .getByRole("combobox", { name: "Metric" })
    .selectOption("Operating costs");
  await expect(panel.getByRole("slider", { name: /^Brent/ })).toHaveCount(0);
  await expect(
    panel.getByRole("slider", { name: /^Rig services index/ }),
  ).toBeVisible();
  // operating cash flow: receivable days appear
  await table.getByRole("rowheader", { name: /Operating cash flow/ }).click();
  await expect(
    panel.getByRole("slider", { name: /^Receivable days/ }),
  ).toBeVisible();
  // the up and down scenario: best above worst
  await page.getByRole("combobox", { name: "Metric" }).selectOption("EBITDA");
  const figure = async (k: string) =>
    Number(
      (
        await table
          .locator(`[class*="spFigures"] div`, { hasText: k })
          .locator("b")
          .innerText()
      ).replace(/[^\d.-]/g, ""),
    );
  await expect(table.locator('[class*="spFigures"]')).toBeVisible();
  expect(await figure("Best case")).toBeGreaterThan(await figure("Worst case"));
  // a named scenario lowers the working forecast against the baseline
  await panel.getByRole("radio", { name: "Oil price slump" }).click();
  await expect(
    table.getByRole("row", { name: /EBITDA/ }).first(),
  ).toContainText("−", { timeout: 30_000 });
  // a segment narrows the scope
  await page
    .getByRole("group", { name: "Segments" })
    .getByRole("button", { name: "Upstream" })
    .click();
  await expect(page.getByText(/Upstream · all regions · USD m/)).toBeVisible();
  // the scope's figures are upstream's, not the group's: its EBITDA baseline below the group's
  await expect
    .poll(async () => figure("Baseline"), { timeout: 30_000 })
    .toBeLessThan(18_000);
  await page.screenshot({
    path: "../docs/verification/2026-11-19-scenario-planner/after/oil-price-slump-upstream-1440.png",
  });
});

test("the paths run on from the last actual, the cases are named, and the scenario agent answers", async ({
  page,
}) => {
  test.setTimeout(240_000);
  await page.goto("/login");
  const s = await page.evaluate(
    async () =>
      (
        await fetch("/api/dev-login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ key: "cvn_cfo" }),
        })
      ).status,
  );
  expect(s).toBe(200);
  // no gap (owner, 19 Nov 2026): every path has the month after the last actual, also when next year is planned
  const plan = await page.evaluate(
    async () =>
      (
        await fetch("/api/fpa-cockpit/planner", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ metric: "EBITDA" }),
        })
      ).json() as Promise<{
        last_month: string;
        chart: { x: string; series: string }[];
      }>,
  );
  const [y, m] = plan.last_month.split("-").map(Number);
  const next = `${m === 12 ? y! + 1 : y}-${String((m! % 12) + 1).padStart(2, "0")}-01`;
  for (const name of [
    "Working forecast",
    "Baseline",
    "Best case",
    "Worst case",
  ])
    expect(
      plan.chart.some((r) => r.series === name && r.x.slice(0, 10) === next),
    ).toBe(true);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/dashboards/fpa-scenarios");
  await expect(
    page.getByRole("heading", { name: /What-if on FY/ }),
  ).toBeVisible({ timeout: 60_000 });
  // the up and the down case are drawn and named on the chart
  const table = page.getByRole("region", { name: "P&L variances" });
  await expect(table.getByText("Best case").first()).toBeVisible();
  await expect(table.getByText("Worst case").first()).toBeVisible();
  // the chat goes to the scenario agent and answers with the planner's own card
  const panel = page.getByRole("complementary", { name: "What-if drivers" });
  await panel.getByRole("tab", { name: "Scenario chat" }).click();
  // at most two example questions, as the Chief of Staff shows them (owner, 19 Nov 2026)
  const examples = panel
    .getByRole("group", { name: "Try asking" })
    .getByRole("button");
  await expect(examples).toHaveCount(2);
  await examples.filter({ hasText: "Which driver matters most?" }).click();
  await expect(panel.getByText("Which driver matters most?")).toBeVisible();
  await expect(panel.getByText(/Scenario agent · proposes only/)).toBeVisible({
    timeout: 120_000,
  });
  await expect(
    panel.getByText(/EBITDA [\d,]+ vs baseline [\d,]+/),
  ).toBeVisible();
});
