import { test, expect } from '@playwright/test';
import { watchErrors } from './helpers';

/* The AI assistant is called the Chief of Staff wherever a person reads it (master outline §3.4/§9). Technical ids
   such as ff.sidekick.coordinator may still be shown in Admin; the word "Sidekick" on its own may not. */

const PAGES = ['/home', '/chat', '/admin/agents', '/admin/tools'];

test('no page calls the assistant "Sidekick"', async ({ page }) => {
	const errors = watchErrors(page);
	for (const route of PAGES) {
		await page.goto(route);
		await page.waitForLoadState('networkidle');
		await expect(page.locator('body'), route).not.toContainText(/\bSidekick\b/);
	}
	expect(errors).toEqual([]);
});

test('the nav, Admin → Agents and Admin → Tools name the Chief of Staff', async ({ page }) => {
	await page.goto('/admin/agents');
	await expect(page.getByText('Chief of Staff', { exact: true }).first()).toBeVisible();
	await page.goto('/admin/tools');
	await expect(page.getByRole('region', { name: 'Chief of Staff capabilities' })).toBeVisible();
	await page.goto('/dashboards');
	await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Chief of Staff' }).first()).toBeAttached();
});
