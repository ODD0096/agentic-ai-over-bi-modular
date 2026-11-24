import { test, expect, type Page } from '@playwright/test';
import { noHorizontalScroll, watchErrors } from './helpers';

/* Your own dashboards on a dashboard-pack organisation (Azirra Basin Energy, synthetic): a person builds one from the
   organisation's tiles and from an AI-made tile, renames, reorders, shares and deletes it. Another organisation can
   never read it, and a colleague in the same organisation can read a shared one but not change it. */

type Summary = { id: number; title: string; shared: boolean; mine: boolean; tiles: { key: string; title: string | null }[] };

const signInAs = async (page: Page, key: 'azirra' | 'admin' | 'azirra_owner') => {
	// signed out first, so the login page does not send the previous account on to its dashboards mid-switch
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	return page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
};

/** Leftovers of an earlier run of this spec, removed through the app's own API. */
const cleanUp = async (page: Page) => {
	const res = await page.request.get('/api/packs/custom-dashboards');
	expect(res.status()).toBe(200);
	for (const d of ((await res.json()) as { dashboards: Summary[] }).dashboards)
		if (d.mine && d.title.startsWith('E2E ')) expect((await page.request.delete(`/api/packs/custom-dashboards/${d.id}`)).status()).toBe(200);
};

/** The tiles on the page (not in a dialog), in the order they are drawn. */
const tileOrder = (page: Page) =>
	page
		.locator('section[aria-label]')
		.filter({ has: page.locator('footer') })
		.evaluateAll((els) => els.filter((e) => !e.closest('[role="dialog"]')).map((e) => e.getAttribute('aria-label')));

const TREND = 'Revenue, operating costs and margin';
const BY_DIVISION = 'Operating margin by division';

test.describe('Your own dashboards (dashboard-pack organisation)', () => {
	test.use({ storageState: { cookies: [], origins: [] } });

	test('build one from two library tiles, rename, reorder, share; it stays after reload; delete it', async ({ page }) => {
		const errors = watchErrors(page);
		expect(await signInAs(page, 'azirra')).toBe(200);
		await cleanUp(page);
		await page.goto('/dashboards/executive');
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });

		// a new dashboard: named in an in-app dialog, never a browser prompt
		page.on('dialog', (d) => {
			errors.push(`browser dialog: ${d.message()}`);
			void d.dismiss();
		});
		await page.getByRole('button', { name: 'New dashboard', exact: true }).click();
		// “+” opens “What should it show?”; “Start empty” keeps the name dialog
		await page.getByRole('button', { name: 'Start empty' }).click();
		const naming = page.getByRole('dialog', { name: 'New dashboard' });
		await naming.getByLabel('Name').fill('E2E board');
		await naming.getByRole('button', { name: 'Create dashboard' }).click();
		await expect(page).toHaveURL(/\/dashboards\/mine\/\d+/);
		const id = Number(/\/dashboards\/mine\/(\d+)/.exec(page.url())![1]);
		await expect(page.getByRole('heading', { level: 1 })).toHaveText('E2E board');
		await expect(page.getByText('This dashboard has no tiles yet')).toBeVisible();

		// two tiles from the library, each previewed with its figures before it is added
		await page.getByRole('toolbar', { name: 'Edit this dashboard' }).getByRole('button', { name: '+ Add from library' }).click();
		const lib = page.getByRole('dialog', { name: 'Add a tile from the library' });
		await expect(lib.getByLabel('Dashboard')).toBeVisible();
		await lib.getByLabel('Dashboard').selectOption('executive');
		for (const name of [TREND, BY_DIVISION]) {
			await lib.getByRole('button', { name: new RegExp(`^${name}`) }).click();
			await expect(lib.getByRole('region', { name })).toContainText(/Source: [A-Z]/, { timeout: 120_000 });
			await lib.getByRole('button', { name: 'Add to dashboard' }).click();
			await expect(lib.getByRole('button', { name: 'Add it again' })).toBeVisible();
		}
		await lib.getByRole('button', { name: 'Done' }).click();
		await expect(lib).toHaveCount(0);
		await expect(page.getByRole('region', { name: BY_DIVISION })).toBeVisible({ timeout: 120_000 });
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
		expect(await tileOrder(page)).toEqual([TREND, BY_DIVISION]);
		for (const foot of await page.locator('section[aria-label] footer').all()) await expect(foot).toContainText(/Source: [A-Z]/);
		await expect(page.getByText('This tile could not be read')).toHaveCount(0);

		// rename
		await page.getByRole('button', { name: 'Rename' }).click();
		const rename = page.getByRole('dialog', { name: 'Rename dashboard' });
		await rename.getByLabel('Name').fill('E2E renamed');
		await rename.getByRole('button', { name: 'Save name' }).click();
		await expect(page.getByRole('heading', { level: 1 })).toHaveText('E2E renamed');

		// reorder
		const moved = page.waitForResponse((r) => r.url().includes(`/api/packs/custom-dashboards/${id}`) && r.request().method() === 'PATCH');
		await page.getByRole('button', { name: `Move ${BY_DIVISION} up` }).click();
		expect((await moved).status()).toBe(200);
		expect(await tileOrder(page)).toEqual([BY_DIVISION, TREND]);

		// share with the organisation
		const shared = page.waitForResponse((r) => r.url().includes(`/api/packs/custom-dashboards/${id}`) && r.request().method() === 'PATCH');
		await page.getByRole('switch', { name: 'Share with my organisation' }).click();
		expect((await shared).status()).toBe(200);
		await expect(page.getByRole('switch', { name: 'Share with my organisation' })).toHaveAttribute('aria-checked', 'true');

		// after a reload: in the switcher after the curated dashboards (the current pill), with name, order and sharing kept
		await page.goto(`/dashboards/mine/${id}`);
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
		const switcher = page.getByRole('navigation', { name: 'Dashboards' });
		await expect(switcher.locator('[aria-current="page"]')).toHaveText('E2E renamed');
		await expect(switcher.locator('[aria-current="page"]')).toHaveAttribute('title', /shared/);
		expect(await switcher.getByRole('link').count()).toBeGreaterThanOrEqual(7);
		// the arrows leave it and come back to it
		await page.getByRole('button', { name: 'Previous dashboard' }).click();
		await expect(page).not.toHaveURL(new RegExp(`/dashboards/mine/${id}`));
		await page.getByRole('button', { name: 'Next dashboard' }).click();
		await expect(page).toHaveURL(new RegExp(`/dashboards/mine/${id}`));
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
		expect(await tileOrder(page)).toEqual([BY_DIVISION, TREND]);
		const saved = (await (await page.request.get('/api/packs/custom-dashboards')).json()) as { dashboards: Summary[] };
		const row = saved.dashboards.find((d) => d.id === id)!;
		expect(row).toMatchObject({ title: 'E2E renamed', shared: true, mine: true });
		expect(row.tiles.map((t) => t.title)).toEqual([BY_DIVISION, TREND]);

		// the period and division filters reach its tiles, like on the curated dashboards
		await page.goto(`/dashboards/mine/${id}?period=quarter&division=DIV-E`);
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
		await expect(page.getByRole('region', { name: BY_DIVISION })).toContainText('Eastern Operations');
		await expect(page.getByRole('region', { name: BY_DIVISION })).not.toContainText('Western Operations');

		// a colleague in the same organisation reads the shared dashboard but cannot change or delete it
		if ((await signInAs(page, 'azirra_owner')) === 200) {
			expect((await page.request.get(`/api/packs/custom-dashboards/${id}`)).status()).toBe(200);
			expect((await page.request.patch(`/api/packs/custom-dashboards/${id}`, { data: { title: 'E2E hijacked' } })).status()).toBe(403);
			expect((await page.request.delete(`/api/packs/custom-dashboards/${id}`)).status()).toBe(403);
		}

		// another organisation (the bank) cannot read, change or delete it, nor add tiles to it; leave the page first,
		// so the open dashboard does not reload its tiles with the other organisation's session
		await page.goto('about:blank');
		expect(await signInAs(page, 'admin')).toBe(200);
		for (const res of [
			await page.request.get(`/api/packs/custom-dashboards/${id}`),
			await page.request.patch(`/api/packs/custom-dashboards/${id}`, { data: { title: 'E2E hijacked' } }),
			await page.request.delete(`/api/packs/custom-dashboards/${id}`),
			await page.request.post(`/api/packs/custom-dashboards/${id}/tiles`, { data: { source: 'pack', dashboard_id: 'executive', tile_id: 'kpis' } }),
		])
			expect([403, 404], await res.text()).toContain(res.status());
		const bankList = await page.request.get('/api/packs/custom-dashboards');
		if (bankList.status() === 200) expect(JSON.stringify(await bankList.json())).not.toContain('E2E renamed');
		else expect([403, 404]).toContain(bankList.status());

		// back as the owner: delete, confirmed in an in-app dialog
		expect(await signInAs(page, 'azirra')).toBe(200);
		await page.goto(`/dashboards/mine/${id}`);
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
		const edit = page.getByRole('button', { name: 'Edit dashboard' });
		if (await edit.isVisible()) await edit.click();
		await page.getByRole('toolbar', { name: 'Edit this dashboard' }).getByRole('button', { name: 'Delete' }).click();
		const confirm = page.getByRole('dialog', { name: 'Delete dashboard' });
		await expect(confirm).toContainText('E2E renamed');
		await confirm.getByRole('button', { name: 'Delete dashboard' }).click();
		await expect(page).toHaveURL(/\/dashboards(\?|$)/);
		await expect(page.getByRole('navigation', { name: 'Dashboards' }).getByRole('link', { name: 'E2E renamed' })).toHaveCount(0);
		expect((await page.request.get(`/api/packs/custom-dashboards/${id}`)).status()).toBe(404);
		expect(errors, errors.join('\n')).toEqual([]);
	});

	// ADR-14 (product owner, 9 Nov 2026): a model writes a new SQL statement only for a question the person asks in chat.
	// The AI-tile box is refused before any model or warehouse runs; a chat answer's visual is pinned instead
	// (pin-to-dashboard.spec.ts). The proposal guard on adding an AI tile stays.
	test('the AI-tile box writes no SQL: it is refused and sends the person to chat', async ({ page }) => {
		expect(await signInAs(page, 'azirra')).toBe(200);
		await cleanUp(page);
		const res = await page.request.post('/api/packs/ai-tiles', {
			data: { question: 'Monthly oil production by division over the last three years', period: 'quarter', division: 'all' },
		});
		expect(res.status(), await res.text()).toBe(403);
		expect(((await res.json()) as { detail: string }).detail).toMatch(/only written for a question you ask in chat/);

		// no proposal exists, so nothing can be added to a dashboard from it
		const dash = (await (await page.request.post('/api/packs/custom-dashboards', { data: { title: 'E2E AI' } })).json()) as Summary;
		const add = await page.request.post(`/api/packs/custom-dashboards/${dash.id}/tiles`, { data: { source: 'ai', proposal_id: 'no-such-proposal' } });
		expect(add.status(), await add.text()).toBe(404);
		const saved = (await (await page.request.get(`/api/packs/custom-dashboards/${dash.id}`)).json()) as { tiles: unknown[] };
		expect(saved.tiles).toEqual([]);
		expect((await page.request.delete(`/api/packs/custom-dashboards/${dash.id}`)).status()).toBe(200);
	});

	test('an approved forecast is added as a tile from the library’s Forecasts group', async ({ page }) => {
		test.setTimeout(240_000);
		const errors = watchErrors(page);
		expect(await signInAs(page, 'azirra')).toBe(200);
		await cleanUp(page);
		const lib = (await (await page.request.get('/api/predict/insights/forecast-tiles')).json()) as {
			kinds: Record<string, string>;
			forecasts: { spec_id: number; name: string }[];
		};
		test.skip(!lib.forecasts.length, 'No prediction has an approved forecast in this environment.');
		const f = lib.forecasts[0];
		// the preview route answers with the approved forecast and refuses what it cannot draw
		expect((await page.request.get(`/api/packs/forecast-preview?spec_id=${f.spec_id}&kind=kpi&horizon=3`)).status()).toBe(200);
		expect((await page.request.get(`/api/packs/forecast-preview?spec_id=${f.spec_id}&kind=pie&horizon=3`)).status()).toBe(422);

		const dash = (await (await page.request.post('/api/packs/custom-dashboards', { data: { title: 'E2E forecast' } })).json()) as Summary;
		await page.goto(`/dashboards/mine/${dash.id}?edit=1`);
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
		await page.getByRole('toolbar', { name: 'Edit this dashboard' }).getByRole('button', { name: '+ Add from library' }).click();
		const dialog = page.getByRole('dialog', { name: 'Add a tile from the library' });
		await dialog.getByLabel('Dashboard').selectOption({ label: 'Forecasts' });
		await dialog.getByRole('button', { name: new RegExp(`^${f.name}`) }).click();
		await dialog.getByLabel('Widget').selectOption('line');
		await dialog.getByLabel('Months ahead').selectOption('6');
		const preview = dialog.getByRole('region', { name: f.name });
		await expect(preview).toContainText('AI forecast', { timeout: 60_000 });
		await expect(preview.getByRole('article')).toBeVisible();
		await dialog.getByRole('button', { name: 'Add to dashboard' }).click();
		await expect(dialog.getByRole('button', { name: 'Add it again' })).toBeVisible();
		await dialog.getByRole('button', { name: 'Done' }).click();
		const tile = page.getByRole('region', { name: f.name });
		await expect(tile).toContainText('AI forecast', { timeout: 60_000 });
		await expect(tile).toContainText('Source: approved forecast');
		await expect(tile.locator('header')).not.toContainText(/certified|provisional/i);
		// stored as a reference, not a copy of the figures
		const saved = (await (await page.request.get('/api/packs/custom-dashboards')).json()) as {
			dashboards: { id: number; tiles: { source: string; spec_id: number; kind: string; horizon: number }[] }[];
		};
		expect(saved.dashboards.find((d) => d.id === dash.id)!.tiles).toEqual([
			expect.objectContaining({ source: 'forecast', spec_id: f.spec_id, kind: 'line', horizon: 6 }),
		]);
		expect((await page.request.post(`/api/packs/custom-dashboards/${dash.id}/tiles`, { data: { source: 'forecast', spec_id: f.spec_id, kind: 'pie' } })).status()).toBe(422);
		expect((await page.request.delete(`/api/packs/custom-dashboards/${dash.id}`)).status()).toBe(200);
		expect(errors, errors.join('\n')).toEqual([]);
	});

	test('at 375 px a dashboard of your own and its editor have no horizontal scroll', async ({ page }) => {
		expect(await signInAs(page, 'azirra')).toBe(200);
		await cleanUp(page);
		const dash = (await (await page.request.post('/api/packs/custom-dashboards', { data: { title: 'E2E narrow' } })).json()) as Summary;
		for (const tile_id of ['kpis', 'margin_trend', 'field_scorecard'])
			expect((await page.request.post(`/api/packs/custom-dashboards/${dash.id}/tiles`, { data: { source: 'pack', dashboard_id: 'executive', tile_id } })).status()).toBe(200);
		await page.setViewportSize({ width: 375, height: 812 });
		await page.goto(`/dashboards/mine/${dash.id}?edit=1`);
		await expect(page.locator('[aria-busy="false"]')).toBeVisible({ timeout: 120_000 });
		await noHorizontalScroll(page);
		await page.getByRole('button', { name: '+ Add from library' }).click();
		const lib = page.getByRole('dialog', { name: 'Add a tile from the library' });
		await lib.getByRole('button', { name: new RegExp(`^${TREND}`) }).click();
		await expect(lib.getByRole('region', { name: TREND })).toBeVisible({ timeout: 120_000 });
		await noHorizontalScroll(page);
		await lib.getByRole('button', { name: 'Close' }).click();
		await page.getByRole('button', { name: '✦ Ask in chat' }).click();
		await expect(page.getByRole('dialog', { name: 'New AI tiles come from chat' })).toBeVisible();
		await noHorizontalScroll(page);
		await page.keyboard.press('Escape');
		expect((await page.request.delete(`/api/packs/custom-dashboards/${dash.id}`)).status()).toBe(200);
	});
});
