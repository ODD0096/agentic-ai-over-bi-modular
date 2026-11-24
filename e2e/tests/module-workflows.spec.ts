import { test, expect } from "@playwright/test";

/* Admin → Modules shows each module's workspaces (owner, 20 Nov 2026: "the workspaces must also be in the modules in
   Admin, an interactive view of the screens"; "these are the Budgeting & FP&A Work Spaces"): the module's nine
   workflows (V3 §11, W1–W9) for every organisation with the module, then what the organisation published; a step
   opens its screen, Next walks the workflow. Signed in as Corvane's administrator. */

test.use({ storageState: { cookies: [], origins: [] } });

test("Budgeting & FP&A lists its nine workspaces and a step opens its screen", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await page.goto("/login");
  const s = await page.evaluate(
    async () =>
      (
        await fetch("/api/dev-login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ key: "cvn_admin" }),
        })
      ).status,
  );
  expect(s).toBe(200);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/admin/modules");
  // the module and its Workflows section are folded shut by default
  await page.getByRole("button", { name: /^›?\s*Budgeting & FP&A/ }).first().click({ timeout: 90_000 });
  await page.getByRole("button", { name: /^›?\s*Workflows/ }).first().click();
  const own = page.getByRole("group", { name: "The module's workspaces" });
  await expect(own.getByRole("article")).toHaveCount(9, { timeout: 90_000 });
  await expect(
    own.getByRole("article", { name: "Year-end Carryover" }),
  ).toBeVisible();
  await own
    .getByRole("article", { name: "Targets & Assumptions" })
    .getByRole("button", { name: /^1\.1 .*: open the screen$/ })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("screen 1 of 4");
  await dialog.getByRole("button", { name: /Next/ }).click();
  await expect(dialog).toContainText("screen 2 of 4");
  await expect(
    dialog.getByRole("link", { name: "Edit in Processes" }),
  ).toBeVisible();
});
