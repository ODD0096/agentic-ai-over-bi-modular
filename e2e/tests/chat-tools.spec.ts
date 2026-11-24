import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* The Tools menu in the chat composer (ADR-20): the person picks the tools a question may use, the API enforces it,
   and every answer says which tools it used. Documents only: a data question gets no SQL; Data only: the SQL engine
   answers. A tool the organisation switched off cannot be chosen. */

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
test.setTimeout(8 * 60_000);

const ask = async (page: Page, q: string) => {
	const before = await page.getByRole('toolbar', { name: 'Answer actions' }).count();
	const parts = await page.locator('.ff-answer').count();
	await page.getByPlaceholder(/Ask|…/).first().fill(q);
	await page.keyboard.press('Enter');
	await expect(page.getByRole('toolbar', { name: 'Answer actions' })).toHaveCount(before + 1, { timeout: 240_000 });
	// a data answer comes in two parts (the text, then the chart or table): read every part of this answer
	const all = await page.locator('.ff-answer').allInnerTexts();
	return all.slice(parts).join('\n').trim();
};

test('Tools in the composer: Documents only, Data only, back to Auto; desktop and 375 px', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.request.put('/api/chat/tools', { data: { tools: [] } });
	await page.goto('/chat');
	const pill = page.getByRole('button', { name: /^Tools:/ });
	await expect(pill).toContainText('Tools · Auto');
	await pill.click();
	const menu = page.getByRole('dialog', { name: 'Tools' });
	for (const name of ['Auto', 'Data', 'Documents', 'Definitions', 'Export']) {
		await expect(menu.getByRole('button', { name: new RegExp(`^${name}`) })).toBeVisible();
	}
	await menu.getByRole('button', { name: /^Documents/ }).click();
	await expect(menu.getByRole('button', { name: /^Documents/ })).toHaveAttribute('aria-pressed', 'true');
	await page.screenshot({ path: 'results/chat-tools-menu-desktop.png' });
	await page.keyboard.press('Escape');
	const chips = page.getByRole('group', { name: 'Chosen tools' });
	await expect(chips).toContainText('Documents');

	// Documents only: a data question is answered from documents, never by the SQL engine
	const docs = await ask(page, 'How many invoices per month in 2026?');
	expect(docs).toContain('Data is not among the tools you chose');
	expect(docs).toContain('Tools used: Documents');
	expect(docs).not.toContain('Tools used: Data');

	// Data only: the SQL engine answers, a query runs
	await pill.click();
	await menu.getByRole('button', { name: /^Documents/ }).click();
	await menu.getByRole('button', { name: /^Data/ }).click();
	await page.keyboard.press('Escape');
	await expect(chips).toContainText('Data');
	const data = await ask(page, 'How many invoices per month in 2026?');
	expect(data).toContain('Tools used: Data');
	expect(data).not.toContain('no query ran');

	// one click back to Auto
	await chips.getByRole('button', { name: 'Back to Auto' }).click();
	await expect(pill).toContainText('Tools · Auto');
	await expect(chips).toHaveCount(0);

	// 375 px: the menu opens inside the screen, no horizontal scroll
	await page.setViewportSize({ width: 375, height: 812 });
	await page.reload();
	await page.getByRole('button', { name: /^Tools:/ }).click();
	await page.getByRole('dialog', { name: 'Tools' }).getByRole('button', { name: /^Definitions/ }).click();
	const box = await page.getByRole('dialog', { name: 'Tools' }).boundingBox();
	expect(box!.x).toBeGreaterThanOrEqual(0);
	expect(box!.x + box!.width).toBeLessThanOrEqual(375);
	const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
	expect(overflow).toBeLessThanOrEqual(0);
	await page.screenshot({ path: 'results/chat-tools-menu-375.png' });
	await page.request.put('/api/chat/tools', { data: { tools: [] } });
	expect(errors, errors.join('\n')).toEqual([]);
});

test('a tool the organisation switched off cannot be chosen', async ({ page }) => {
	await as(page, 'azirra');
	const off = await page.request.put('/api/packs/admin/library/tools/cap%3Aknowledge.search', {
		data: { enabled: false, reason: 'e2e: documents off for a moment' },
	});
	expect(off.status()).toBe(200);
	try {
		const listed = await (await page.request.get('/api/chat/tools')).json();
		const docs = listed.tools.find((t: { id: string }) => t.id === 'documents');
		expect(docs.available).toBe(false);
		expect(docs.reason).toContain('Admin → Tools');
		expect((await page.request.put('/api/chat/tools', { data: { tools: ['documents'] } })).status()).toBe(403);
		await page.goto('/chat');
		await page.getByRole('button', { name: /^Tools:/ }).click();
		await expect(page.getByRole('dialog', { name: 'Tools' }).getByRole('button', { name: /^Documents/ })).toBeDisabled();
	} finally {
		await page.request.put('/api/packs/admin/library/tools/cap%3Aknowledge.search', {
			data: { enabled: true, reason: 'e2e done, documents on again' },
		});
	}
});
