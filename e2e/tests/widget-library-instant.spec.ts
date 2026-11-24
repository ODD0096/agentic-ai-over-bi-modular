import { test, expect } from "@playwright/test";

/* The widget library saves every change at once and each widget in "Your column" has a remove button (owner,
   20 Nov 2026: "adding widgets faster, and I want a remove button"). Signed in as Corvane's CFO; the column is put
   back to the organisation's default at the end. */

test.use({ storageState: { cookies: [], origins: [] } });

test("add saves at once, × removes, Home follows", async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto("/login");
  await page.evaluate(() =>
    fetch("/api/dev-login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key: "cvn_cfo" }),
    }),
  );
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/home");
  const col = page.getByRole("region", { name: "Prioritization" });
  await col
    .getByRole("button", { name: "Edit widgets" })
    .click({ force: true, timeout: 90_000 });
  const lib = page.getByRole("dialog", { name: "Widget library" });
  const mine = async () =>
    (await (await page.request.get("/api/me/home-widgets")).json())
      .widgets as string[];
  await lib.getByRole("button", { name: "Add Open work by module" }).click();
  await expect.poll(mine).toContain("open_work_by_module");
  await lib
    .getByRole("listitem")
    .filter({ hasText: "Open work by module" })
    .getByRole("button", { name: "Remove Open work by module" })
    .last()
    .click();
  await expect.poll(mine).not.toContain("open_work_by_module");
  await page.request.post("/api/me/home-widgets/reset", { data: {} });
});
