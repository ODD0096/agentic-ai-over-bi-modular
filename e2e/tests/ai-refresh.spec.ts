import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* AI refresh (Admin): the platform checks every minute whether an organisation's data changed and writes its AI
   content again; the administrator sees the checks and runs and can start one. Same for every organisation. */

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

for (const org of ['azirra', 'admin'] as const) {
	test(`the AI refresh page shows the checks and runs (${org === 'azirra' ? 'Azirra' : 'the bank'})`, async ({ page }) => {
		const errors = watchErrors(page);
		await as(page, org);
		await page.goto('/admin/ai-refresh');
		await expect(page.getByRole('heading', { level: 1, name: 'AI refresh' })).toBeVisible();
		const status = page.getByRole('region', { name: 'Status' });
		await expect(status).toContainText('Last check');
		await expect(status).not.toContainText('never', { timeout: 120_000 });
		await expect(page.getByRole('region', { name: 'Runs' }).locator('tbody tr').first()).toBeVisible({ timeout: 120_000 });
		const v = await (await page.request.get('/api/packs/admin/ai-refresh')).json();
		expect(v.state.asof).toMatch(/^\d{4}-\d{2}-\d{2}$/);
		expect(v.tiles).toBeGreaterThan(0);
		expect(errors, errors.join('\n')).toEqual([]);
	});
}

test('a person without the admin role cannot see or start the AI refresh', async ({ page }) => {
	await as(page, 'azirra_owner');
	expect((await page.request.get('/api/packs/admin/ai-refresh')).status()).toBe(403);
	expect((await page.request.post('/api/packs/admin/ai-refresh')).status()).toBe(403);
});

test('composing a dashboard starts with a few questions that sharpen the request', async ({ page }) => {
	await as(page, 'azirra');
	const r = await page.request.post('/api/packs/custom-dashboards/interview', { data: { prompt: 'something about costs' } });
	expect(r.status()).toBe(200);
	const body = (await r.json()) as { questions: { question: string; options: string[]; multiple: boolean }[] };
	expect(body.questions.length).toBeLessThanOrEqual(3);
	for (const q of body.questions) {
		expect(q.question.length).toBeGreaterThan(5);
		expect(q.options.length).toBeGreaterThanOrEqual(1);
	}
});
