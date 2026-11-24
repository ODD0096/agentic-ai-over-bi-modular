import { test, expect, type Page } from "@playwright/test";

/* Admin → Data Operations → Data & AI Flow Explorer (docs/specs/00_MASTER_CLAUDE_CODE_PROMPT_EN.md). Every node comes
   from the organisation's records: Qarnet's GL pipeline run, its checks and its not-certified Finance Actuals; a module
   without records says so; a node opens a centered pop-up with six tabs; impact, quality, help, export; no page scroll
   sideways on a phone. A member who is not an administrator is refused by the API. */

test.use({ storageState: { cookies: [], origins: [] } });

async function signIn(page: Page, key: string) {
  await page.goto("/login");
  const s = await page.evaluate(
    async (k) =>
      (
        await fetch("/api/dev-login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ key: k }),
        })
      ).status,
    key,
  );
  expect(s).toBe(200);
}

const nodes = (page: Page) =>
  page.locator(
    'section[aria-label="Visual dependency map"] button[class*="__node "]',
  );

async function open(page: Page, path = "/admin/data-flow") {
  await signIn(page, "qrn_admin");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(path);
  await expect(nodes(page).first()).toBeVisible({ timeout: 90_000 });
}

test("the Qarnet GL path comes from its recorded run and stays not certified", async ({
  page,
}) => {
  await open(page);
  await expect(
    page.getByRole("button", { name: /^Pipeline: Extract & refresh · SAP GL/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: /^Candidate dataset: Finance Actuals candidate\. Observed\. Quality: pass/,
    }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: /^Data product: Finance Actuals\./ })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Business context")).toBeVisible({
    timeout: 30_000,
  });
  await expect(dialog).toContainText("registry_not_available");
  await expect(dialog.getByRole("tab")).toHaveCount(6);
  await dialog.getByRole("tab", { name: "Lineage" }).click();
  await expect(dialog.getByText(/pipeline_run run-/).first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(":focus")).toHaveAttribute(
    "aria-label",
    /^Data product: Finance Actuals/,
  );
});

test("impact, quality, quick help and export", async ({ page }) => {
  await open(page);
  await page
    .getByRole("button", {
      name: /^Candidate dataset: Finance Actuals candidate/,
    })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Show impact", exact: true })
    .click();
  await expect(page.getByRole("status")).toContainText("confirmed");
  const quality = page.getByRole("button", { name: "Quality", exact: true });
  await quality.click();
  await expect(quality).toHaveAttribute("aria-pressed", "false");
  await page.getByRole("button", { name: "How to read this map" }).click();
  await expect(page.getByRole("dialog").locator("ol li")).toHaveCount(6);
  await page.keyboard.press("Escape");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export map", exact: true }).click();
  expect((await download).suggestedFilename()).toMatch(/^flow-module-/);
});

test("a module without records says so instead of drawing a graph", async ({
  page,
}) => {
  await open(page, "/admin/data-flow?view=module&module_id=cash_treasury");
  await expect(
    page.getByText("No traced dependencies yet", { exact: true }),
  ).toBeVisible();
  await expect(nodes(page)).toHaveCount(1);
});

test("the agent view without a run replays nothing", async ({ page }) => {
  await open(page, "/admin/data-flow?view=agent");
  await expect(
    page.getByRole("button", { name: "Replay run", exact: true }),
  ).toBeDisabled();
  await expect(page.getByLabel("Recorded run")).toHaveValue("");
});

test("a phone: no sideways page scroll, a node opens its pop-up", async ({
  page,
}) => {
  await signIn(page, "qrn_admin");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/admin/data-flow");
  await expect(nodes(page).first()).toBeVisible({ timeout: 90_000 });
  const [scroll, width] = await page.evaluate(() => [
    document.documentElement.scrollWidth,
    innerWidth,
  ]);
  expect(scroll).toBeLessThanOrEqual(width);
  await nodes(page).first().scrollIntoViewIfNeeded();
  await nodes(page).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("a member who is not an administrator is refused by the API", async ({
  page,
}) => {
  await signIn(page, "qrn_analyst");
  const status = await page.evaluate(
    async () => (await fetch("/api/admin/data-ops/flow/facets")).status,
  );
  expect(status).toBe(403);
});
