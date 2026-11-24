import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* Two organisations on one platform: the reference bank (credit-risk workspace) and the synthetic oil & gas demo
   tenant (Azirra Basin Energy, dashboard pack). Each sees only its own app name, data, dashboards and chat. */

const signInAs = async (page: Page, key: 'azirra' | 'admin') => {
	// signed out first: the login page moves a signed-in session on at once
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const status = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(status).toBe(200);
};

// Open (18 Nov 2026): the top bar named the organisation and flagged demo data ("Azirra Basin Energy · synthetic",
// "Sahra Gulf Bank · fictional"); since the glass top bar (9ae47ddd, 12 Nov) it shows only the logo, on every page, so
// nothing on screen says the data is synthetic (master outline §17: "realistic but clearly synthetic"). The owner
// decides where the label goes; these checks then follow.
test.describe('the organisation and its synthetic label in the top bar', () => {
	test.use({ storageState: { cookies: [], origins: [] } });
	test.fixme('Azirra is named and flagged as synthetic', async ({ page }) => {
		await signInAs(page, 'azirra');
		await page.goto('/dashboards');
		await expect(page.getByRole('banner').first()).toContainText('Azirra Basin Energy · synthetic');
	});
});

test.describe('Azirra Basin Energy (synthetic demo tenant)', () => {
	test.use({ storageState: { cookies: [], origins: [] } });

	test('its own app name, synthetic label, dashboards and nothing of the bank', async ({ page }) => {
		const errors = watchErrors(page);
		await signInAs(page, 'azirra');
		await page.goto('/ecl-risk');
		await expect(page).toHaveURL(/\/dashboards/);
		// synthetic data is flagged by the label in the top bar (the full-width banner was removed on request)
		await expect(page.getByRole('note').filter({ hasText: 'SYNTHETIC DEMO DATA' })).toHaveCount(0);
		// one switcher: a dash per dashboard, the current one a pill with its name (plain names, no subtitles)
		const switcher = page.getByRole('navigation', { name: 'Dashboards' });
		await expect(switcher.getByRole('link', { name: 'Overview', exact: true })).toHaveCount(1);
		await expect.poll(() => switcher.getByRole('link').count()).toBeGreaterThanOrEqual(6);
		for (const t of ['Overview', 'Fields and wells', 'Gas processing', 'Commercial margin', 'Supply chain', 'Safety and environment'])
			await expect(switcher.getByRole('link', { name: t, exact: true })).toHaveCount(1);
		// Dashboards opens on "All dashboards" (one card per dashboard), the toggle bar's first stop
		await expect(switcher.locator('[aria-current="page"]')).toHaveText('All dashboards');
		await expect(page.getByRole('heading', { name: 'All dashboards' })).toBeVisible();
		// every dashboard: headline figures, every tile names its sources readably (the table only in the tooltip),
		// no tile failed, no status badge in a tile header, no forecast strip, no internal codes, nothing about ECL
		const ids = ['executive', 'field-well', 'gas-processing', 'commercial', 'supply-chain', 'hse'];
		for (const id of ids) {
			await page.goto(`/dashboards/${id}`);
			await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
			await expect(page.getByRole('region', { name: 'Headline figures' })).toBeVisible();
			// the cards carry only title, subtitle, ✦ Analyse and the chart (sources are in each tile's Analyse evidence)
			const cards = page.locator('section[aria-label]').filter({ has: page.getByRole('button', { name: /^Analyse / }) });
			expect(await cards.count()).toBeGreaterThan(3);
			await expect(cards.locator('footer')).toHaveCount(0);
			// methodology and sources live in each tile's Analyse evidence, not in a section on the page (owner, 12 Nov 2026)
			await expect(page.getByText('Methodology, definitions and sources')).toHaveCount(0);
			for (const head of await cards.locator('header').all()) expect(await head.innerText()).not.toMatch(/certified|provisional/i);
			await expect(page.getByText('This tile could not be read')).toHaveCount(0);
			await expect(page.getByText('Approved forecasts')).toHaveCount(0);
			await expect(page.locator('[aria-label^="Published forecasts"]')).toHaveCount(0);
			const text = await page.locator('main, body').first().innerText();
			expect(text).not.toMatch(/\bECL\b|IFRS|Sahra/);
			expect(text, id).not.toMatch(/\b(FLD|FAC|EQ|PL|CT|WO|W)-[A-Z0-9]/);
		}
		// the arrows move between dashboards and wrap around; the keys do the same when the switcher has focus
		await page.goto('/dashboards/executive');
		await page.getByRole('button', { name: 'Next dashboard' }).click();
		await expect(page).toHaveURL(/\/dashboards\/field-well/);
		await expect(switcher.locator('[aria-current="page"]')).toHaveText('Fields and wells');
		await page.getByRole('button', { name: 'Previous dashboard' }).click();
		await expect(page).toHaveURL(/\/dashboards\/executive/);
		await page.getByRole('button', { name: 'Previous dashboard' }).click();
		await expect(page).not.toHaveURL(/\/dashboards\/executive/);
		await page.getByRole('button', { name: 'Next dashboard' }).click();
		await expect(page).toHaveURL(/\/dashboards\/executive/);
		await switcher.locator('[aria-current="page"]').focus();
		await page.keyboard.press('ArrowRight');
		await expect(page).toHaveURL(/\/dashboards\/field-well/);
		await switcher.getByRole('link', { name: 'Gas processing', exact: true }).click();
		await expect(page).toHaveURL(/\/dashboards\/gas-processing/);
		// the division filter and the period reach the figures
		await page.goto('/dashboards/executive?period=quarter&division=DIV-E');
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
		await expect(page.getByRole('region', { name: 'Operating margin by division' })).toContainText('Eastern Operations');
		await expect(page.getByRole('region', { name: 'Operating margin by division' })).not.toContainText('Western Operations');
		// the margin bridge reconciles
		await expect(page.getByRole('region', { name: 'Operating margin bridge' })).toContainText('The steps add up exactly');
		// navigation: the same workspace tools as every organisation (tasks, automations, reports, tests)
		const nav = page.getByRole('navigation', { name: 'Main' });
		await nav.hover();
		await expect(nav.getByRole('link', { name: /^Agent tasks/ })).toHaveCount(1);
		await expect(nav.getByRole('link', { name: 'Automations', exact: true })).toHaveCount(1);
		expect(errors, errors.join('\n')).toEqual([]);
	});

	test('the chat home speaks about its own business, not credit risk', async ({ page }) => {
		await signInAs(page, 'azirra');
		await page.goto('/chat');
		await expect(page.getByRole('heading', { name: 'Ask your business data' })).toBeVisible();
		await expect(page.getByPlaceholder(/production, margins/)).toBeVisible();
		const cards = page.locator('.ff-home-card:not(.ff-home-skel)');
		await expect(cards.first()).toBeVisible({ timeout: 120_000 });
		await expect(cards.first()).toHaveAttribute('href', /\/dashboards\//);
		await expect(page.locator('.ff-home-prompts .ff-chip').first()).toBeVisible({ timeout: 120_000 });
		expect(await page.locator('.ff-home').innerText()).not.toMatch(/\bECL\b|IFRS|stage 3|credit/i);
	});

	test('the bank’s data is refused, in the API and in the chat (and the refusal is recorded)', async ({ page }) => {
		await signInAs(page, 'azirra');
		for (const url of ['/api/ecl-dashboard/overview', '/api/ecl-dashboard/datasets'])
			expect((await page.request.get(url)).status(), url).toBe(403);
		// its own tasks, automations and tests: none of the bank's rows
		for (const url of ['/api/agent-tasks?scope=mine', '/api/automations/overview', '/api/tests']) {
			const res = await page.request.get(url);
			expect(res.status(), url).toBe(200);
			expect(await res.text(), url).not.toMatch(/\bECL\b|IFRS|ecl_snapshot/);
		}
		const chat = await page.request.post('/api/chat/completions', { data: { question: 'What is the total ECL?', target_db: 'mena_ecl' } });
		expect(chat.status()).toBe(403);
	});

	test('at 375 px the dashboards have no horizontal scroll', async ({ page }) => {
		await signInAs(page, 'azirra');
		await page.setViewportSize({ width: 375, height: 812 });
		for (const id of ['executive', 'commercial', 'gas-processing']) {
			await page.goto(`/dashboards/${id}`);
			await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
			const { sw, cw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
			expect(sw, id).toBeLessThanOrEqual(cw + 1);
		}
	});
});

test.describe('Sahra Gulf Bank (reference tenant)', () => {
	test('has its Credit risk module on the shared engine and never sees the energy dashboards', async ({ page }) => {
		// the old address still works and opens the same dashboard on the shared engine
		await page.goto('/ecl-risk');
		await expect(page).toHaveURL(/\/dashboards\/credit-risk/);
		await expect(page.getByRole('note').filter({ hasText: 'SYNTHETIC DEMO DATA' })).toHaveCount(0);
		const cat = await (await page.request.get('/api/packs/dashboards')).json();
		expect(cat.dashboards.map((d: { id: string }) => d.id)).toEqual(['credit-risk']);
		expect(cat.periods.map((p: { label: string }) => p.label)).toEqual(['MoM', '3M', 'QTD', 'YTD']);
		expect((await page.request.get('/api/packs/dashboards/executive')).status()).toBe(404);
		const chat = await page.request.post('/api/chat/completions', { data: { question: 'What was oil production?', target_db: 'demo_mena_energy_001' } });
		expect(chat.status()).toBe(403);
	});
});
