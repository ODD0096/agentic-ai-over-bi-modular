import { test, expect } from "@playwright/test";

/* D2's Variance Investigation (owner, 19 Nov 2026: the D2 reference's pop-up): the KPI opens it wide; the bridge
   reconciles budget to actual through price, volume, lifting cost and other; a driver and a view can be picked; the
   key metrics sit below. Signed in as the Corvane CFO. */

test.use({ storageState: { cookies: [], origins: [] } });

test("the investigation opens from the KPI and follows the chosen driver", async ({ page }) => {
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
  await page.goto("/dashboards/fpa-performance");
  await page.getByRole("button", { name: /^Open Actual vs budget, last month/ }).click({ timeout: 60_000 });
  const pop = page.getByRole("dialog");
  await expect(pop.getByRole("heading", { name: /Variance Investigation · Upstream EBITDA/ })).toBeVisible();
  // the four checks graded apart (VE-P0-08), never the old always-true "Calculation reconciled"
  await expect(pop.getByText(/^\d+ of \d+ fields complete$/)).toBeVisible();
  await expect(pop.getByText(/^Ties to GL · difference 0\.0 \/ 0\.0$/)).toBeVisible();
  await expect(pop.getByText(/^Drivers [+−]\d/)).toBeVisible();
  await expect(pop.getByText("Calculation reconciled")).toHaveCount(0);
  await pop.getByRole("radio", { name: "Volume" }).click();
  await expect(pop.getByRole("complementary", { name: "Volume in detail" })).toContainText("total gap");
  await pop.getByRole("tab", { name: "By field" }).click();
  await expect(pop.getByText(/Volume by field, last month/)).toBeVisible();
  await expect(pop.locator("table")).toContainText("vs Prior year");
  await page.screenshot({ path: "../docs/verification/2026-11-19-variance-investigation/after/investigation-volume-by-field-1440.png" });
});
