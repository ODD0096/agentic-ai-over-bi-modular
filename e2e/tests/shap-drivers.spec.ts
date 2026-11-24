import { test, expect } from "@playwright/test";

/* The driver analysis's SHAP tab (owner, 19 Nov 2026): on Forecast & Outlook the tab reads the stored SHAP explanation
   of Corvane's approved forecast run, overall and for one month (baseline + contributions = the month's value).
   Signed in as the Corvane CFO, who is not on the model team: the approved runs are open to every member. */

test.use({ storageState: { cookies: [], origins: [] } });

test("the SHAP tab shows the approved model, overall and per month", async ({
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
  await page.goto("/dashboards/fpa-forecast");
  // the SHAP tab sits in the block's Drivers tab, for the metric chosen
  await page
    .getByRole("option", { name: /^Upstream production/ })
    .click({ timeout: 60_000 });
  await page.getByRole("tab", { name: "Drivers" }).click();
  await page.getByRole("tab", { name: "SHAP" }).click();
  const period = page.getByRole("combobox", { name: "Period" });
  await expect(period).toBeVisible({ timeout: 60_000 });
  await expect(period).toHaveValue("all");
  await expect(
    page.getByText(/Average absolute SHAP contribution per month/),
  ).toBeVisible();
  const month = await period.locator("option").last().getAttribute("value");
  await period.selectOption(month!);
  await expect(page.getByText(/baseline .* \+ contributions = /)).toBeVisible();
});
