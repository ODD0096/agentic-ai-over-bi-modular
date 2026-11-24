import { test, expect, type Page } from "@playwright/test";
import { noHorizontalScroll, watchErrors } from "./helpers";

/* Admin → Widgets shows the registry as live previews (owner, 19 Nov 2026: "show me the previews of the widgets
   here"): a widget this organisation can read draws its real result; one it cannot says why (the module or permission
   it needs), and those come after the ones that draw. The table stays one click away. */

test.use({ storageState: { cookies: [], origins: [] } });

async function asCorvaneAdmin(page: Page) {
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
    "cvn_admin",
  );
  expect(status).toBe(200);
}

test("Admin → Widgets: live previews, the drawable first, a blocked one says why; the table one click away", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const errors = watchErrors(page);
  await asCorvaneAdmin(page);
  const reg = (await page.evaluate(async () =>
    (await fetch("/api/widgets/admin/definitions")).json(),
  )) as {
    definitions: { logical_id: string; preview_blocked: string | null }[];
  };
  const open = reg.definitions.filter((d) => !d.preview_blocked);
  const blocked = reg.definitions.filter((d) => d.preview_blocked);
  expect(open.length).toBeGreaterThan(0);
  await page.goto("/admin/widgets");
  const grid = page.getByRole("list", { name: "Widget previews" });
  await expect(grid.getByRole("listitem")).toHaveCount(reg.definitions.length);
  // the ones that can draw come first, and the first of them draws a figure or says why it has none
  await expect(grid.getByRole("listitem").first()).toHaveAttribute(
    "aria-label",
    new RegExp(`^${open[0].logical_id} `),
  );
  await expect(
    grid.getByRole("listitem").first().getByText("Reading the figures…"),
  ).toHaveCount(0, { timeout: 90_000 });
  if (blocked.length) {
    const card = grid.getByRole("listitem", {
      name: new RegExp(`^${blocked[0].logical_id} `),
    });
    await expect(card).toContainText(
      `No preview here: this widget ${blocked[0].preview_blocked}`,
    );
  }
  // one forecast widget, the prediction its variable (owner, 19 Nov 2026): no card per prediction, a picker instead
  await expect(
    grid.getByRole("listitem", { name: /^FCST\d*-\d{3} / }),
  ).toHaveCount(0);
  const fc = grid.getByRole("listitem", { name: /^FCST-01 / });
  if (await fc.count()) {
    const pick = fc.getByRole("combobox");
    const opts = await pick.locator("option").all();
    expect(opts.length).toBeGreaterThan(0);
    if (opts.length > 1) {
      const second = await opts[1].textContent();
      await pick.selectOption((await opts[1].getAttribute("value")) ?? "");
      await expect(fc).toContainText(
        `Forecast: ${(second ?? "").split(" · prediction")[0]}`,
        {
          timeout: 60_000,
        },
      );
    }
  }
  await page.getByRole("tab", { name: "Table" }).click();
  await expect(grid).toHaveCount(0);
  await expect(page.getByRole("table").first()).toContainText(
    open[0].logical_id,
  );
  await noHorizontalScroll(page);
  expect(errors).toEqual([]);
});
