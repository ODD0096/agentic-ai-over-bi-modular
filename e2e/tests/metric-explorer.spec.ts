import { test, expect, type Page } from "@playwright/test";

/* Forecast & Outlook as the owner's photos of the earlier build (19 Nov 2026: "the whole forecasting page exactly like
   this; the rest of the details as a pop-up"): a table of forecasts by metric; a row opens the forecast detail — the
   metric's top three candidate models, its figures, the tabs Metrics (the trend with the current month in the middle,
   comparisons that switch on and off, the month-by-month figures), Drivers (correlation per period, sensitivity,
   SHAP), Accuracy & back-test and Assumptions & lineage, and the AI Insights for that metric beside them.
   Signed in as the Corvane CFO. */

test.use({ storageState: { cookies: [], origins: [] } });

async function open(page: Page) {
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
  await expect(
    page.getByRole("row", { name: /: open the forecast detail$/ }),
  ).toHaveCount(5, { timeout: 60_000 });
}

async function detail(page: Page, row: string, metric: string) {
  await page
    .getByRole("row", { name: `${row}: open the forecast detail` })
    .click();
  const dialog = page.getByRole("dialog", { name: /^Forecast detail/ });
  await expect(dialog).toBeVisible();
  await expect(
    dialog.getByRole("region", { name: `${metric} by month` }),
  ).toBeVisible();
  return dialog;
}

test("a row opens its metric's detail; comparisons switch on and off", async ({
  page,
}) => {
  test.setTimeout(240_000);
  await open(page);
  const dialog = await detail(page, "Production volume", "Upstream production");
  await expect(dialog.getByRole("tab", { name: "Metrics" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(
    dialog.getByText(/Actuals to Oct 2026, the forecast after it/),
  ).toBeVisible();
  // production has no plan: no plan switch; the prior year switches on and off again
  await expect(dialog.getByRole("button", { name: /^vs Plan/ })).toHaveCount(0);
  const py = dialog.getByRole("button", { name: /^vs Prior year/ });
  await py.click();
  await expect(py).toHaveAttribute("aria-pressed", "true");
  await expect(
    dialog.getByRole("img", { name: /Line chart: .*Prior year/ }),
  ).toBeVisible();
  await py.click();
  await expect(py).toHaveAttribute("aria-pressed", "false");
  await expect(
    dialog.getByRole("img", { name: /Line chart: (?!.*Prior year)/ }),
  ).toBeVisible();
  // what it predicts at each month: six months back, the current month, and the approved model's twelve ahead
  await expect(
    dialog.getByRole("row", { name: /^Oct 2026 · now/ }),
  ).toBeVisible();
  await expect(dialog.getByRole("row", { name: / · forecast/ })).toHaveCount(
    12,
  );
});

test("drivers, SHAP and back-test belong to the chosen metric", async ({
  page,
}) => {
  test.setTimeout(240_000);
  await open(page);
  const dialog = await detail(page, "Production volume", "Upstream production");
  // the top three models sit above the figures and the tabs
  await expect(
    dialog
      .getByRole("radiogroup", { name: "Candidate models" })
      .getByRole("radio"),
  ).toHaveCount(3);
  await dialog.getByRole("tab", { name: "Drivers" }).click();
  await expect(
    dialog.getByText(/How strongly each driver moves with Upstream production/),
  ).toBeVisible();
  await dialog.getByRole("tab", { name: "SHAP" }).click();
  await expect(dialog.getByRole("combobox", { name: "Period" })).toBeVisible({
    timeout: 60_000,
  });
  await expect(
    dialog.getByText(/SHAP of the approved model .* for Upstream production\./),
  ).toBeVisible();
  await dialog.getByRole("tab", { name: "Accuracy & back-test" }).click();
  await expect(
    dialog.getByText(
      /back-test accuracy of the promoted model for Upstream production/,
    ),
  ).toBeVisible();
  // Group revenue's model is deployed too: its SHAP is that model's (or says it has none yet)
  await page.getByRole("button", { name: "Close" }).first().click();
  const rev = await detail(page, "Net revenue", "Group revenue");
  await rev.getByRole("tab", { name: "Drivers" }).click();
  await rev.getByRole("tab", { name: "SHAP" }).click();
  await expect(
    rev.getByText(
      /SHAP of the approved model .* for Group revenue\.|No SHAP explanation for Group revenue yet/,
    ),
  ).toBeVisible({ timeout: 90_000 });
});

test("each forecast comes from its approved model, named in the row and the detail", async ({
  page,
}) => {
  test.setTimeout(240_000);
  await open(page);
  // every metric's model was approved and deployed by the administrator (19 Nov 2026): no row waits
  await expect(
    page
      .getByRole("row", { name: /: open the forecast detail$/ })
      .getByText("Awaiting approval"),
  ).toHaveCount(0);
  const dialog = await detail(page, "EBITDA", "Group EBITDA");
  // the approved version is the first card, and its months are drawn
  const first = dialog
    .getByRole("radiogroup", { name: "Candidate models" })
    .getByRole("radio")
    .first();
  await expect(first).toContainText("Approved");
  await expect(
    dialog.getByText("Model forecast (approved)").first(),
  ).toBeVisible();
});

test("the variance tree switches metric; a metric is added and removed", async ({
  page,
}) => {
  test.setTimeout(240_000);
  await open(page);
  await page.goto("/dashboards/fpa-performance");
  const metric = page.getByRole("radiogroup", { name: "Metric" });
  await expect(metric.getByRole("radio")).toHaveCount(3, { timeout: 60_000 });
  await expect(metric.getByRole("radio", { name: "EBITDA" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await metric.getByRole("radio", { name: "Revenue" }).click();
  await expect(metric.getByRole("radio", { name: "Revenue" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await page.getByRole("button", { name: "+ Add metric" }).click();
  await page
    .getByRole("dialog", { name: "Add a metric" })
    .getByRole("button", { name: "G&A" })
    .click();
  await expect(metric.getByRole("radio", { name: "G&A" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await metric.getByRole("button", { name: "Remove G&A" }).click();
  await expect(metric.getByRole("radio")).toHaveCount(3);
});
