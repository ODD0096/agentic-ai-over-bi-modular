import { test, expect, type Page } from '@playwright/test';
import { noHorizontalScroll, watchErrors } from './helpers';

/* Pin a chat visual to your own dashboard, then arrange it on the grid (Azirra Basin Energy, synthetic). A data
   question in chat draws a chart; "Pin to dashboard" puts it on a new dashboard of the person's own. The tile shows the
   same figures as the chat (the API re-runs the query the chat ran, read-only), and its place on the 12-column grid is
   kept after a move and a resize and a reload. At 375 px the grid is one column and the page never scrolls sideways. */

type Summary = { id: number; title: string; mine: boolean };
type Rendered = { tiles: { key: string; source: string; title: string; rows: Record<string, unknown>[]; live?: boolean; layout: { x: number; y: number; w: number; h: number } }[] };

test.use({ storageState: { cookies: [], origins: [] } });
test.setTimeout(8 * 60_000);

const signIn = async (page: Page, key: string) => {
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const s = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(s).toBe(200);
};

const cleanUp = async (page: Page) => {
	const res = await page.request.get('/api/packs/custom-dashboards');
	expect(res.status()).toBe(200);
	for (const d of ((await res.json()) as { dashboards: Summary[] }).dashboards)
		if (d.mine && d.title.startsWith('E2E pin')) expect((await page.request.delete(`/api/packs/custom-dashboards/${d.id}`)).status()).toBe(200);
};

const QUESTION = 'How many invoices per month in 2026?';

test('pin a chat chart to a new dashboard, see the same figures, move and resize it, reload; 375 px', async ({ page }) => {
	const errors = watchErrors(page);
	await signIn(page, 'azirra');
	await page.request.put('/api/chat/tools', { data: { tools: [] } });
	await cleanUp(page);

	// a data question in chat: the answer has a chart and its action row
	await page.goto('/chat');
	await page.getByPlaceholder(/Ask|…/).first().fill(QUESTION);
	await page.keyboard.press('Enter');
	const actions = page.getByRole('toolbar', { name: 'Answer actions' }).last();
	await expect(actions).toBeVisible({ timeout: 240_000 });
	const pinBtn = actions.getByRole('button', { name: 'Pin to dashboard' });
	await expect(pinBtn).toBeVisible({ timeout: 60_000 });
	await pinBtn.scrollIntoViewIfNeeded();
	await page.screenshot({ path: 'results/pin-chat-desktop.png' });
	// at 375 px the action and its dialog fit without sideways scroll
	await page.setViewportSize({ width: 375, height: 812 });
	await pinBtn.scrollIntoViewIfNeeded();
	await noHorizontalScroll(page);
	await page.screenshot({ path: 'results/pin-chat-375.png' });
	await pinBtn.click();
	await expect(page.getByRole('dialog', { name: 'Pin to a dashboard' })).toBeVisible();
	await noHorizontalScroll(page);
	await page.screenshot({ path: 'results/pin-dialog-375.png' });
	await page.keyboard.press('Escape');
	await page.setViewportSize({ width: 1440, height: 900 });

	// pin it to a new dashboard of my own
	await pinBtn.click();
	const dialog = page.getByRole('dialog', { name: 'Pin to a dashboard' });
	await dialog.getByRole('radio', { name: /New dashboard/ }).check();
	await dialog.getByLabel('New dashboard name').fill('E2E pinned board');
	await dialog.getByLabel('Tile title').fill('E2E invoices per month');
	await page.screenshot({ path: 'results/pin-dialog-desktop.png' });
	const pinned = page.waitForResponse((r) => /\/api\/packs\/custom-dashboards\/\d+\/pins$/.test(r.url()) && r.request().method() === 'POST');
	await dialog.getByRole('button', { name: 'Pin', exact: true }).click();
	const res = await pinned;
	expect(res.status(), await res.text()).toBe(201);
	const conversationId = (res.request().postDataJSON() as { conversation_id: string }).conversation_id;
	await expect(dialog.getByText(/On “E2E pinned board”/)).toBeVisible();
	await dialog.getByRole('link', { name: 'Open dashboard' }).click();
	await expect(page).toHaveURL(/\/dashboards\/mine\/\d+/);
	const id = Number(/\/dashboards\/mine\/(\d+)/.exec(page.url())![1]);

	// the tile is there, says where it comes from, and has the chat's figures
	const tile = page.getByRole('region', { name: 'E2E invoices per month' });
	await expect(tile).toBeVisible({ timeout: 120_000 });
	await expect(tile).toContainText('From chat');
	await expect(tile).toContainText(QUESTION);
	const conv = await (await page.request.get(`/api/conversations/${conversationId}`)).json();
	const chartMsg = (conv.messages as { content: string }[]).filter((m) => /^```chart/.test(m.content)).pop()!;
	const fence = JSON.parse(/```(?:chart|chart-carousel)\s*\n([\s\S]*?)```/.exec(chartMsg.content)![1]);
	const chart = fence.data ? fence : fence.charts[0];
	const valueKey: string = chart.series[0].key;
	const chatValues = (chart.data as Record<string, unknown>[]).map((r) => Number(r[valueKey]));
	const dash = (await (await page.request.get(`/api/packs/custom-dashboards/${id}`)).json()) as Rendered;
	const t = dash.tiles.find((x) => x.title === 'E2E invoices per month')!;
	expect(t.source).toBe('chat');
	expect(t.live).toBe(true);
	expect(t.rows.map((r) => Number(r.value))).toEqual(chatValues);
	await page.screenshot({ path: 'results/pin-dashboard-desktop.png', fullPage: true });

	// edit mode: drag the tile one column right by its handle, then widen it by its corner; each is saved
	await page.getByRole('button', { name: 'Edit dashboard' }).click();
	const cell = page.locator(`[data-tile-key="${t.key}"]`);
	const before = (await cell.getAttribute('data-layout'))!.split(',').map(Number);
	const handle = page.getByRole('button', { name: 'Move or resize E2E invoices per month' });
	const grid = await page.getByLabel('Dashboard tiles').boundingBox();
	const colW = (grid!.width + 12) / 12;
	const hb = (await handle.boundingBox())!;
	let saved = page.waitForResponse((r) => r.url().endsWith(`/api/packs/custom-dashboards/${id}`) && r.request().method() === 'PATCH');
	await page.mouse.move(hb.x + hb.width / 2, hb.y + hb.height / 2);
	await page.mouse.down();
	await page.mouse.move(hb.x + hb.width / 2 + colW * 0.5, hb.y + hb.height / 2, { steps: 4 });
	await page.mouse.move(hb.x + hb.width / 2 + colW * 1.1, hb.y + hb.height / 2, { steps: 4 });
	await page.mouse.up();
	expect((await saved).status()).toBe(200);
	const corner = (await cell.locator('[data-resize]').boundingBox())!;
	saved = page.waitForResponse((r) => r.url().endsWith(`/api/packs/custom-dashboards/${id}`) && r.request().method() === 'PATCH');
	await page.mouse.move(corner.x + 8, corner.y + 8);
	await page.mouse.down();
	await page.mouse.move(corner.x + 8 + colW * 2.1, corner.y + 8 + 68, { steps: 6 });
	await page.mouse.up();
	expect((await saved).status()).toBe(200);
	const after = (await cell.getAttribute('data-layout'))!.split(',').map(Number);
	expect(after[0]).toBe(before[0] + 1);
	expect(after[2]).toBe(before[2] + 2);
	expect(after[3]).toBe(before[3] + 1);
	await page.screenshot({ path: 'results/pin-grid-edit-desktop.png', fullPage: true });

	// the keyboard does the same: Shift + ArrowDown makes it one row taller
	saved = page.waitForResponse((r) => r.url().endsWith(`/api/packs/custom-dashboards/${id}`) && r.request().method() === 'PATCH');
	await handle.focus();
	await page.keyboard.press('Shift+ArrowDown');
	expect((await saved).status()).toBe(200);
	const kept = `${after[0]},${after[1]},${after[2]},${after[3] + 1}`;
	await expect(cell).toHaveAttribute('data-layout', kept);

	// after a reload the place is the same
	await page.reload();
	await expect(page.getByRole('region', { name: 'E2E invoices per month' })).toBeVisible({ timeout: 120_000 });
	await expect(page.locator(`[data-tile-key="${t.key}"]`)).toHaveAttribute('data-layout', kept);

	// 375 px: one column, no sideways scroll
	await page.setViewportSize({ width: 375, height: 812 });
	await page.reload();
	await expect(page.getByRole('region', { name: 'E2E invoices per month' })).toBeVisible({ timeout: 120_000 });
	await expect(page.getByLabel('Dashboard tiles')).toHaveAttribute('data-grid-cols', '1');
	await noHorizontalScroll(page);
	await page.screenshot({ path: 'results/pin-dashboard-375.png', fullPage: true });

	await cleanUp(page);
	expect(errors).toEqual([]);
});
