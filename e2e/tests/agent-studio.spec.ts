import { test, expect, type Page } from "@playwright/test";

/* Admin → Agents as the Agent Studio (owner, 19 Nov 2026: rebuilt from docs/specs/agent-studio.tsx, keeping the
   current pictures of the agents; then "the Chief of Staff alone on its page, the exact skills, bullet points, click
   through on the tools, module agents one under another with a divider per module"). Every number on it is the
   platform's (team, registry, library). Signed in as Corvane's administrator. */

test.use({ storageState: { cookies: [], origins: [] } });

async function open(page: Page) {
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
  await page.goto("/admin/agents");
  await expect(page.getByRole("heading", { name: "Agent Store" })).toBeVisible(
    {
      timeout: 60_000,
    },
  );
}

test("the Chief of Staff alone; its specialists, their exact skills and tools click through", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await open(page);
  const tabs = page
    .getByRole("tablist", { name: "Agent Store" })
    .getByRole("tab");
  await expect(tabs).toHaveCount(5);
  // the Chief of Staff is a functional agent, on top of that tab, which opens first (owner, 19 Nov 2026)
  // the module agents are the first tab and open first (owner, 20 Nov 2026)
  await expect(tabs.first()).toHaveText(/^Module agents/);
  await expect(tabs.first()).toHaveAttribute("aria-selected", "true");
  // the functional agents in the same shape: the Chief of Staff in its own section on top
  await tabs.filter({ hasText: /^Functional agents/ }).click();
  await expect(page.getByRole("region", { name: "Executive orchestrator" })).toBeVisible({ timeout: 60_000 });
  await tabs.filter({ hasText: /^Module agents/ }).click();
  const fpa = page.getByRole("region", { name: "Budgeting & FP&A" });
  await expect(fpa).toBeVisible({ timeout: 60_000 });
  await expect(fpa).toContainText("01.02 · Forecasting");
  await fpa.getByRole("button", { name: /Noura/ }).first().click();
  const preview = page.getByRole("dialog", { name: "Noura: quick preview" });
  await expect(preview).toBeVisible();
  // the exact skills and the tools as bullet lists
  const skills = preview.getByRole("region", { name: /^Skills/ });
  await expect(skills.getByRole("listitem").first()).toBeVisible();
  await skills.getByRole("button", { name: /Finance verification/ }).click();
  const skill = page.getByRole("dialog", { name: /: skill preview$/ });
  await expect(
    skill.getByRole("region", { name: "Used by agents" }),
  ).toContainText("Noura");
  await skill.getByRole("button", { name: "Back" }).click();
  await expect(
    page.getByRole("dialog", { name: "Noura: quick preview" }),
  ).toBeVisible();
  // a tool opens its own preview with the agents that use it
  await page
    .getByRole("dialog", { name: "Noura: quick preview" })
    .getByRole("region", { name: "Tools" })
    .getByRole("button")
    .first()
    .click();
  const tool = page.getByRole("dialog", { name: /: tool preview$/ });
  await expect(
    tool.getByRole("region", { name: "Agents that use it" }),
  ).toContainText("Noura");
  await expect(page.locator("body")).not.toContainText(/\bSidekick\b/);
});

test("module agents one under another; functional agents, tools, skills and the governance", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await open(page);
  const tab = (name: RegExp) =>
    page
      .getByRole("tablist", { name: "Agent Store" })
      .getByRole("tab", { name });
  // the registry has loaded: the functional agents' count is on its tab
  await expect(tab(/^Functional agents/)).not.toContainText(/\b0\b/, {
    timeout: 60_000,
  });
  await tab(/^Module agents/).click();
  const fpa = page.getByRole("region", { name: "Planning & Performance" });
  await expect(
    fpa.getByRole("heading", { name: "Planning & Performance" }),
  ).toBeVisible();
  await expect(fpa.getByRole("button", { name: /^Noura, / })).toBeVisible();
  await expect(page.getByRole("region", { name: "Data" })).toBeVisible();
  await tab(/^Functional agents/).click();
  await expect(
    page.getByRole("button", {
      name: /^Chat assistant, Chat: open the quick preview$/,
    }),
  ).toBeVisible();
  await tab(/^Tools$/).click();
  await page.getByRole("button", { name: /^SQL engine/ }).click();
  await expect(
    page.getByRole("dialog", { name: "SQL engine: tool preview" }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await tab(/^Skills$/).click();
  await page
    .getByRole("textbox", { name: "Search skills" })
    .fill("verification");
  await page
    .getByRole("button", { name: /Finance verification/ })
    .first()
    .click();
  await expect(
    page.getByRole("dialog", { name: /: skill preview$/ }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await page
    .getByRole("button", { name: /Registry & prompt governance/ })
    .click();
  await expect(
    page.getByRole("dialog", { name: "Registry and prompt governance" }),
  ).toBeVisible();
});

test("plugins with an honest status, and a specialist's edit: skills, tools only narrowed", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await open(page);
  const tab = (name: RegExp) =>
    page
      .getByRole("tablist", { name: "Agent Store" })
      .getByRole("tab", { name });
  await tab(/^Plugins/).click();
  // connected only where the platform reaches it; Outlook, SharePoint and Bloomberg are listed, not connected
  await expect(
    page.getByRole("region", { name: "Connected today" }),
  ).toBeVisible({ timeout: 60_000 });
  await expect(
    page.getByRole("button", { name: /^Organisation warehouse: Connected$/ }),
  ).toBeVisible();
  for (const name of [
    "Outlook mail and calendar",
    "SharePoint and OneDrive",
    "Bloomberg",
  ])
    await expect(
      page.getByRole("button", {
        name: new RegExp(`^${name}: (Not connected|Requested)$`),
      }),
    ).toBeVisible();
  await page
    .getByRole("button", { name: /^Outlook mail and calendar:/ })
    .click();
  const outlook = page.getByRole("dialog", {
    name: "Outlook mail and calendar: plugin",
  });
  await expect(
    outlook.getByRole("region", { name: "Agents could only draft" }),
  ).toContainText("A draft email");
  await expect(
    outlook.getByRole("region", { name: "Connecting needs" }),
  ).toContainText("admin consent");
  await page.keyboard.press("Escape");
  // a specialist's edit: on or off, at most five skills, only its own tools
  await tab(/^Module agents/).click();
  await page.getByRole("button", { name: /^Noura, / }).click();
  await page
    .getByRole("dialog", { name: "Noura: quick preview" })
    .getByRole("button", { name: /Edit agent/ })
    .click();
  const edit = page.getByRole("dialog", { name: "Edit Noura" });
  await expect(edit.getByRole("group", { name: /^Skills/ })).toContainText(
    "/ 5",
  );
  await expect(
    edit.getByRole("group", { name: /^Tools/ }).getByRole("checkbox"),
  ).toHaveCount(4);
  await expect(
    edit.getByRole("textbox", { name: /Organisation instructions/ }),
  ).toBeVisible();
});

test("an agent's edit: model, effort, hosting (only what the platform calls), cost limit and plugins", async ({
  page,
}) => {
  test.setTimeout(180_000);
  await open(page);
  // owner, 19 Nov 2026: "cost limits, the LLM model, where hosted (Azure etc), plugins" — for every agent
  await page
    .getByRole("tablist", { name: "Agent Store" })
    .getByRole("tab", { name: /^Module agents/ })
    .click();
  await page.getByRole("button", { name: /^Noura, / }).click();
  await page
    .getByRole("dialog", { name: "Noura: quick preview" })
    .getByRole("button", { name: /Edit agent/ })
    .click();
  const edit = page.getByRole("dialog", { name: "Edit Noura" });
  const models = edit.getByRole("group", { name: /^Model/ });
  await expect(models.getByRole("radio")).toHaveCount(4);
  await expect(
    models.getByRole("radio", { name: /Claude Opus 5\.5/ }),
  ).toBeEnabled();
  await expect(
    edit.getByRole("radiogroup", { name: "Effort" }).getByRole("radio"),
  ).toHaveCount(4);
  // hosting: this platform's gateway is chosen; Azure, AWS and Google are listed, not configured, requestable
  const hosting = edit.getByRole("group", { name: /^Hosting/ });
  await expect(
    hosting.getByRole("radio", { name: /This platform's model gateway/ }),
  ).toBeChecked();
  for (const host of [
    "Microsoft Foundry (Azure)",
    "Amazon Bedrock",
    "Google Cloud Vertex AI",
  ])
    await expect(
      hosting.getByRole("radio", {
        name: new RegExp(host.replace(/[()]/g, "\\$&")),
      }),
    ).toBeDisabled();
  await expect(
    hosting
      .getByRole("button", {
        name: /Not configured · request|Requested · withdraw/,
      })
      .first(),
  ).toBeVisible();
  await expect(
    edit.getByRole("spinbutton", { name: /Daily cost limit \(USD\)/ }),
  ).toBeVisible();
  const plugins = edit.getByRole("group", { name: /^Plugins/ });
  await expect(
    plugins.getByRole("checkbox", { name: /Organisation warehouse/ }),
  ).toBeChecked();
});
