import { test, expect } from "@playwright/test";

/* Scenario Planning's driver bridge (owner, 19 Nov 2026: "yes, as a what-if; improve the model; add what-ifs"): the
   FP&A team's named scenarios come from the warehouse; picking one moves the next twelve months against the plan path
   and the bridge names each driver's effect; a slider moves one driver. Signed in as the Corvane CFO. */

test.use({ storageState: { cookies: [], origins: [] } });

test("a named what-if and a slider move the next twelve months", async ({ page }) => {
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
  const scenarios = page.getByRole("radiogroup", { name: "Scenario" });
  await expect(scenarios.getByRole("radio")).toHaveCount(6, { timeout: 60_000 });
  const main = page.getByRole("region", { name: "Next twelve months" });
  await expect(main.getByText("the plan path, no driver moved")).toBeVisible();
  await scenarios.getByRole("radio", { name: /^Oil price slump/ }).click();
  await expect(main.getByText(/^−[\d,]+ \(−[\d.]+%\) vs the plan path$/)).toBeVisible({ timeout: 30_000 });
  const why = page.getByRole("complementary", { name: "What moves the result" });
  await expect(why.getByText(/^Brent −/)).toBeVisible();
  await expect(why.getByText(/loose fit, R²/)).toBeVisible();
  await page.screenshot({ path: "../docs/verification/2026-11-19-scenario-planning/after/oil-price-slump-1440.png" });
  // a slider: crack spread up a tenth lifts the result against the plan path
  await page.getByRole("button", { name: "Reset" }).click();
  await page.getByRole("slider", { name: "Crack spread, % change" }).fill("10");
  await expect(main.getByText(/^\+[\d,]+ \(\+[\d.]+%\) vs the plan path$/)).toBeVisible({ timeout: 30_000 });
  await expect(why.getByText(/^Crack spread \+/)).toBeVisible();
});
