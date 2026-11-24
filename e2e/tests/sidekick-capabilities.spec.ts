import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* Admin → Tools: the Chief of Staff harness capabilities next to the tools — what each does, when it may run (SQL only for
   the person's own chat question about the data, ADR-14), limits, status and use; an administrator switches one off
   for the organisation with a reason, and back on. Works the same for every organisation. */

const as = async (page: Page, key: string) => {
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const s = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(s).toBe(200);
};

test.use({ storageState: { cookies: [], origins: [] } });

const CAPS = ['SQL engine', 'Document search', 'Open a cited passage', 'Semantic layer search', 'Finance verification'];

for (const org of ['azirra', 'admin']) {
	test(`${org}: capabilities shown with rules, limits, status and use; switched off and on with a reason`, async ({ page }) => {
		const errors = watchErrors(page);
		await as(page, org);
		await page.goto('/admin/tools');
		const section = page.getByRole('region', { name: 'Chief of Staff capabilities' });
		await expect(section).toBeVisible();
		for (const name of CAPS) await expect(section.getByRole('article', { name })).toBeVisible();
		const sql = section.getByRole('article', { name: 'SQL engine' });
		// the rule's wording, without internal references such as "(ADR-14)": they are stripped for administrators (audit AD7)
		await expect(sql).toContainText('Only for your own chat question about the data');
		await expect(section).not.toContainText(/\((?:ADR|D)-\d+\)/);
		await expect(sql).toContainText('This rule is fixed: it cannot be loosened here.');
		await expect(sql).toContainText('scheduled jobs');
		await expect(sql).toContainText('calls per chat turn');
		await expect(sql).toContainText(/Not used yet|calls ·/);
		await expect(sql).toContainText('reads data');
		await page.setViewportSize({ width: 1440, height: 3400 });
		await section.screenshot({ path: `results/sidekick-capabilities-${org}-desktop.png` });
		await page.setViewportSize({ width: 1440, height: 900 });

		// switch Finance verification off for the organisation, with a reason, from the page
		const fv = section.getByRole('article', { name: 'Finance verification' });
		await fv.getByRole('button', { name: /Switch off Finance verification/ }).click();
		const dialog = page.getByRole('dialog');
		await dialog.getByLabel('Reason').fill('E2E check of the capability switch');
		await dialog.getByRole('button', { name: 'Save' }).click();
		await expect(fv.getByRole('button', { name: /Allow Finance verification/ })).toHaveAttribute('aria-pressed', 'false');
		await expect(fv).toContainText('Switched off for your organisation');
		const lib = await (await page.request.get('/api/packs/admin/library')).json();
		const row = lib.capabilities.find((c: { id: string }) => c.id === 'finance.verify');
		expect(row.status).toBe('switched_off');

		// the SQL rule cannot be changed through the switch
		const tryRule = await page.request.put('/api/packs/admin/library/tools/cap%3Adata.sql_read', {
			data: { content_skill: 'builtin:report:board', reason: 'e2e: try to change a rule' },
		});
		expect(tryRule.status()).toBe(422);

		// back on
		const back = await page.request.put('/api/packs/admin/library/tools/cap%3Afinance.verify', {
			data: { enabled: true, reason: 'e2e done, allowed again' },
		});
		expect(back.status()).toBe(200);
		await page.reload();
		await expect(
			page.getByRole('region', { name: 'Chief of Staff capabilities' }).getByRole('article', { name: 'Finance verification' }).getByRole('button', { name: /Switch off/ }),
		).toHaveAttribute('aria-pressed', 'true');

		// 375 px: no horizontal scroll
		await page.setViewportSize({ width: 375, height: 812 });
		await page.reload();
		await expect(page.getByRole('region', { name: 'Chief of Staff capabilities' })).toBeVisible();
		const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
		expect(overflow).toBeLessThanOrEqual(0);
		await page.setViewportSize({ width: 375, height: 5200 });
		await page.getByRole('region', { name: 'Chief of Staff capabilities' }).screenshot({ path: `results/sidekick-capabilities-${org}-375.png` });
		expect(errors.filter((e) => !e.includes('422 PUT')), errors.join('\n')).toEqual([]);
	});
}

test('a person without the admin role cannot switch a capability', async ({ page }) => {
	await as(page, 'azirra_owner');
	const r = await page.request.put('/api/packs/admin/library/tools/cap%3Afinance.verify', { data: { enabled: false, reason: 'not an admin' } });
	expect(r.status()).toBe(403);
});
