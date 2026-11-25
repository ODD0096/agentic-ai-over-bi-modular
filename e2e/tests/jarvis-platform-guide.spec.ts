import { expect, test } from "@playwright/test";

test.use({ storageState: { cookies: [], origins: [] } });

test("Jarvis opens a dashboard, changes scope, and remains available", async ({
  page,
  baseURL,
}) => {
  const login = await page.request.post("/api/dev-login", {
    headers: { Origin: baseURL! },
    data: { key: "cvn_cfo" },
  });
  expect(login.ok()).toBeTruthy();

  // Render the existing dashboard against a small fixture so the journey does not depend on warehouse seeding.
  const dashboard = {
    id: "fpa-performance",
    title: "Performance & Variance",
    layout: "cockpit",
  };
  const periods = [
    { value: "mom", label: "Month" },
    { value: "ytd", label: "YTD" },
  ];
  await page.route("**/api/packs/dashboards", (route) =>
    route.fulfill({
      json: {
        asof: "2026-10-31",
        periods,
        default_period: "ytd",
        filters: [
          {
            id: "entity",
            label: "Entity",
            all_label: "All entities",
            options: [{ value: "UP", label: "Upstream" }],
          },
        ],
        dashboards: [dashboard],
      },
    }),
  );
  await page.route("**/api/packs/dashboards/fpa-performance?*", (route) => {
    const query = new URL(route.request().url()).searchParams;
    const period = query.get("period");
    return route.fulfill({
      json: {
        ...dashboard,
        period,
        period_label: periods.find(({ value }) => value === period)?.label,
        windows: { cur_end: "2026-10-31" },
        filters: { entity: query.get("entity") },
        tiles: [],
      },
    });
  });
  await page.goto("/home");

  const launcher = page.getByRole("button", { name: "Jarvis", exact: true });
  await launcher.click();
  const guide = page.getByRole("region", { name: "Jarvis platform guide" });
  const input = guide.getByRole("textbox", {
    name: "Ask Jarvis to open a view",
  });
  const command = async (text: string) => {
    await input.fill(text);
    await input.press("Enter");
  };

  await command("Show October 2026 performance for Upstream");
  await expect(page).toHaveURL(
    /\/dashboards\/fpa-performance\?entity=UP&period=mom$/,
  );
  await expect(
    page.getByRole("heading", { name: "Performance & Variance", exact: true }),
  ).toBeVisible();
  await expect(guide).toBeVisible();
  await expect(guide.getByRole("status")).toHaveText(
    /Performance & Variance.*Upstream.*Month/,
  );

  await command("Show YTD");
  await expect(page).toHaveURL(
    /\/dashboards\/fpa-performance\?entity=UP&period=ytd$/,
  );
  await expect(guide.getByRole("status")).toHaveText(
    /Performance & Variance.*Upstream.*YTD/,
  );

  await command("Show performance then submit it");
  await expect(
    guide.getByRole("link", { name: "Ask Chief of Staff" }),
  ).toBeVisible();
  await expect(page).toHaveURL(
    /\/dashboards\/fpa-performance\?entity=UP&period=ytd$/,
  );

  await page.route("**/api/packs/dashboards", (route) =>
    route.fulfill({ status: 503 }),
  );
  await command("Open Workspaces");
  await expect(page).toHaveURL(/\/projects$/);
  await expect(guide.getByRole("status")).toHaveText("Workspaces");
  await input.press("Escape");
  await expect(guide).toBeHidden();
  await expect(launcher).toBeFocused();
});
