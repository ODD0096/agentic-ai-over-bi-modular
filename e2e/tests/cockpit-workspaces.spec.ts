import { test, expect, type Page } from '@playwright/test';

/* The AI Cockpit's fourth column, "Workspaces and Tasks" (owner, 18 Nov 2026): separate project blocks with coloured
   stage bars, a legend that floats in on hover without moving anything, and the tasks as a tab that folds shut.
   Dashboard KPI values are drawn in dots and still read as text. Cedarline (fictional) has processes; the Corvane
   CFO reads the dashboards. */

test.use({ storageState: { cookies: [], origins: [] } });

async function signIn(page: Page, key: string) {
	await page.goto('/login');
	const s = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(s).toBe(200);
}

test('Workspaces and Tasks: project blocks, a hover legend that moves nothing, a tasks tab that folds', async ({ page }) => {
	await signIn(page, 'cdl_admin');
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/home');
	await expect(page.getByRole('heading', { name: 'Workspaces and Tasks' })).toBeVisible({ timeout: 60_000 });
	const section = page.getByRole('region', { name: 'Workspaces' });
	// one block per process (Cedarline's processes belong to projects outside this person's list), plus Start a workflow
	await expect.poll(async () => section.getByRole('link').count()).toBeGreaterThan(2);
	// projects are no longer a block of the Prioritization column
	await expect(page.getByText('Your workspaces', { exact: true })).toHaveCount(0);
	const legend = section.getByRole('list', { name: 'What the colours mean' });
	await page.mouse.move(0, 0);
	await expect(legend).toHaveCSS('opacity', '0');
	const first = section.getByRole('link').first();
	const before = await first.boundingBox();
	await first.hover();
	await expect(legend).toHaveCSS('opacity', '1');
	await page.waitForTimeout(600);
	const after = await first.boundingBox();
	expect(Math.abs((after?.x ?? 0) - (before?.x ?? 0))).toBeLessThan(1); // nothing moved sideways for the legend
	// the tasks tab is there only when there is open work, and then folds shut
	const toggle = page.getByRole('button', { name: /^⌄?\s*Tasks/ });
	if (await toggle.count()) {
		await expect(toggle).toHaveAttribute('aria-expanded', 'true');
		await toggle.click();
		await expect(toggle).toHaveAttribute('aria-expanded', 'false');
		await expect.poll(async () => (await page.locator('#c-tasklist-body').boundingBox())?.height ?? 0).toBeLessThan(2);
	} else {
		await expect(page.getByText('No open work.')).toHaveCount(0);
	}
});

test('dashboard KPI values are drawn in dots and still read as their figures', async ({ page }) => {
	await signIn(page, 'cvn_cfo');
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/dashboards/fpa-executive');
	const v = page.locator('[class*="__kpiVal"]').first();
	await expect(v).toBeVisible({ timeout: 60_000 });
	await expect(v.locator('svg circle').first()).toBeAttached();
	expect(await v.innerText()).toMatch(/\d/);
});
