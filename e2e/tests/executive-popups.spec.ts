import { test, expect, type Page } from '@playwright/test';

/* Executive Overview pop-ups (owner, 18 Nov 2026): a KPI opens its month-by-month pop-up with AI Insights; a statement
   panel opens the three statements' monthly breakdown (tabs, line picker, monthly table) with AI Insights and the
   recommendations below it. Signed in as the Corvane CFO. */

test.use({ storageState: { cookies: [], origins: [] } });

async function open(page: Page) {
	await page.goto('/login');
	const s = await page.evaluate(
		async () => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: 'cvn_cfo' }) })).status,
	);
	expect(s).toBe(200);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/dashboards/fpa-executive');
	await expect(page.locator('[class*="fitCard"]').first()).toBeVisible({ timeout: 60_000 });
}

test('a KPI opens its own month-by-month pop-up', async ({ page }) => {
	test.setTimeout(240_000);
	await open(page);
	await page.getByRole('button', { name: 'Open Capex by month' }).click();
	const pop = page.getByRole('dialog');
	await expect(pop.getByRole('heading', { name: 'Capex by month' })).toBeVisible();
	await expect(pop.getByRole('heading', { name: 'AI Insights' })).toBeVisible();
	await expect(pop.getByRole('img', { name: /Line chart: .*Actual/ })).toBeVisible();
});

test('a statement opens the monthly breakdown with its tab, lines and table', async ({ page }) => {
	test.setTimeout(240_000);
	await open(page);
	await page.getByRole('button', { name: 'Balance sheet' }).first().click();
	const pop = page.getByRole('dialog');
	await expect(pop.getByRole('heading', { name: /The three statements · monthly breakdown/ })).toBeVisible();
	await expect(pop.getByRole('tab', { name: 'Balance sheet' })).toHaveAttribute('aria-selected', 'true');
	await pop.getByRole('button', { name: /^Payables/ }).first().click();
	await expect(pop.getByRole('region', { name: 'Payables by month' })).toBeVisible();
	await pop.getByRole('tab', { name: 'Cash flow' }).click();
	await expect(pop.getByRole('region', { name: /Operating cash flow by month/ })).toBeVisible();
	await expect(pop.locator('table').first()).toContainText('Variance');
	await expect(pop.getByRole('heading', { name: 'AI Insights' })).toBeVisible();
});
