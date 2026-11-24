import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* PowerPoint export and weekly reports for a dashboard-pack organisation (the synthetic Azirra tenant). The deck is
   drawn on the server from the dashboards' own queries, so it is fast and every figure is a row. */

test.use({ storageState: { cookies: [], origins: [] } });

const as = async (page: Page, key: string) => {
	// signed out first: the login page moves a signed-in session on at once
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const s = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(s).toBe(200);
};

test('Export never downloads the instant deck: without the deck runner the request waits for it', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.route('**/api/packs/designed-decks', (r) =>
		r.request().method() === 'GET'
			? r.fulfill({ json: { decks: [], runner: { reachable: false, agent: 'claude', ready: false } } })
			: r.fulfill({ status: 202, json: { id: 0, status: 'queued' } }),
	);
	let downloaded = false;
	page.on('download', () => (downloaded = true));
	await page.goto('/dashboards/executive');
	await page.getByRole('button', { name: 'Export' }).click();
	const item = page.getByRole('menuitem', { name: /This dashboard/ });
	await expect(item).toContainText('not reachable now');
	await expect(page.locator('a[href*="/api/packs/export/pptx"]')).toHaveCount(0);
	const posted = page.waitForRequest((r) => r.url().endsWith('/api/packs/designed-decks') && r.method() === 'POST');
	await item.click();
	expect((await posted).postDataJSON().engine).toBe('opus');
	await expect(page.getByRole('status')).toContainText('Opus 5.5');
	expect(downloaded).toBe(false);
	expect(errors, errors.join('\n')).toEqual([]);
});

test('a weekly report is scheduled from a dashboard and made on demand by Opus 5.5', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto('/dashboards/executive');
	await page.getByRole('button', { name: 'Export' }).click();
	await page.getByRole('menuitem', { name: /Weekly report/ }).click();
	const dlg = page.getByRole('dialog', { name: 'Weekly report' });
	await dlg.getByLabel('Name').fill('Monday operations report');
	await dlg.getByLabel('Every').selectOption('0');
	await dlg.getByRole('button', { name: 'Schedule' }).click();
	await expect(page.getByRole('status')).toContainText('Scheduled');
	await page.goto('/reports');
	const list = page.getByRole('list', { name: 'Weekly reports' });
	const item = list.getByRole('listitem').filter({ hasText: 'Monday operations report' }).first();
	await expect(item).toContainText('Every Monday');
	// "Make it now" asks the agent (Opus 5.5 by default) for the deck, never the instant deck; the run itself is
	// answered here so the test does not start a real agent (packs/tests/test_reports_agent.py covers the server)
	await page.route('**/api/packs/reports/schedules/*/run', (r) =>
		r.fulfill({ json: { id: 0, title: 'Monday operations report', status: 'queued', queued: true, engine: 'opus' } }),
	);
	await item.getByRole('button', { name: 'Make it now' }).click();
	await expect(page.getByRole('status')).toContainText('Opus 5.5 is writing the slides');
	// tidy up: the schedule
	await item.getByRole('button', { name: 'Delete' }).click();
	await expect(list.getByRole('listitem').filter({ hasText: 'Monday operations report' })).toHaveCount(0);
	// another organisation has Reports too (one engine for everyone) but never sees these
	await as(page, 'admin');
	const bank = await page.request.get('/api/packs/reports');
	expect(bank.status()).toBe(200);
	expect(JSON.stringify(await bank.json())).not.toContain('Monday operations report');
	expect(errors, errors.join('\n')).toEqual([]);
});

test('the deck can be written in a skill or a prompt of the organisation', async ({ page }) => {
	await as(page, 'azirra');
	const lib = await (await page.request.get('/api/packs/reports/prompts')).json();
	expect(lib.skills.map((x: { key: string }) => x.key)).toContain('board');
	const res = await page.request.get('/api/packs/export/pptx?dashboards=executive&style=board', { timeout: 120_000 });
	expect(res.status()).toBe(200);
	expect((await res.body()).subarray(0, 2).toString()).toBe('PK');
	// a prompt of your own, chosen in the weekly report dialog
	await page.goto('/reports');
	await page.getByRole('button', { name: 'New weekly report' }).click();
	const dlg = page.getByRole('dialog', { name: 'Weekly report' });
	await dlg.getByLabel('Writing style').selectOption('__new');
	const np = dlg.getByRole('group', { name: 'New prompt' });
	await np.getByLabel('Name').fill('Short management note');
	await np.getByLabel('Instruction').fill('One short sentence per slide, lead with cost.');
	await np.getByRole('button', { name: 'Save prompt' }).click();
	await expect(dlg.getByLabel('Writing style')).toHaveValue(/prompt:\d+/);
	await dlg.getByRole('button', { name: 'Cancel' }).click();
	const mine = (await (await page.request.get('/api/packs/reports/prompts')).json()).prompts.filter((p: { name: string }) => p.name === 'Short management note');
	for (const p of mine) await page.request.delete(`/api/packs/reports/prompts/${p.id}`);
});

test('with the deck runner, Export asks Opus 5.5 or SlidePoise for the deck', async ({ page }) => {
	await as(page, 'azirra');
	await page.route('**/api/packs/designed-decks', (r) =>
		r.request().method() === 'GET'
			? r.fulfill({ json: { decks: [], runner: { reachable: true, agent: 'codex', ready: true } } })
			: r.fulfill({ status: 202, json: { id: 0, status: 'queued' } }),
	);
	await page.goto('/dashboards/executive');
	await page.getByRole('button', { name: 'Export' }).click();
	// Opus 5.5 is the default choice
	await expect(page.getByRole('radio', { name: 'Opus 5.5' })).toHaveAttribute('aria-checked', 'true');
	await expect(page.getByRole('combobox', { name: /Slides/ })).toHaveValue('10');
	const posted = page.waitForRequest((r) => r.url().endsWith('/api/packs/designed-decks') && r.method() === 'POST');
	await page.getByRole('radio', { name: 'SlidePoise' }).click();
	await page.getByRole('menuitem', { name: /This dashboard.*SlidePoise/ }).click();
	const body = (await posted).postDataJSON();
	expect(body.dashboards.length).toBe(1);
	expect(body.engine).toBe('slidepoise');
	await expect(page.getByRole('status')).toContainText('SlidePoise');
	// back to Opus 5.5 (the choice is kept while the page is open)
	await page.getByRole('button', { name: 'Export' }).click();
	await page.getByRole('radio', { name: 'Opus 5.5' }).click();
	await expect(page.getByRole('radio', { name: 'Opus 5.5' })).toHaveAttribute('aria-checked', 'true');
	const again = page.waitForRequest((r) => r.url().endsWith('/api/packs/designed-decks') && r.method() === 'POST');
	await page.getByRole('menuitem', { name: /All dashboards.*Opus/ }).click();
	expect((await again).postDataJSON().engine).toBe('opus');
});
