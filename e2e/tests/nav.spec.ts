import { test, expect } from '@playwright/test';

test.describe('Sidebar: AI Cockpit, Analyse, Work and Data (the admin settings live in the admin console)', () => {
	// the current navbar (owner decisions 12-13 Nov 2026): the chat is the Chief of Staff, Forecasts and the widget
	// library are no items, the old task list is folded into Agent tasks
	test('the four groups and their items; the Chief of Staff is current on the chat; Data opens the ontology explorer', async ({ page }) => {
		await page.goto('/chat');
		const nav = page.getByRole('navigation', { name: 'Main' });
		await nav.hover();
		for (const area of ['AI Cockpit', 'Analyse', 'Work', 'Data']) await expect(nav.getByRole('group', { name: area })).toBeVisible();
		await expect(nav.getByRole('group', { name: 'Settings' })).toHaveCount(0);
		for (const item of ['AI Cockpit', 'Chief of Staff', 'Dashboards', 'Workspaces', 'Spaces', 'Automations', 'Catalog', 'Ontology explorer'])
			await expect(nav.getByRole('link', { name: item, exact: true })).toBeVisible();
		// Agent tasks may carry its review count in its name
		await expect(nav.getByRole('link', { name: /^Agent tasks/ })).toBeVisible();
		for (const gone of ['Forecasts', 'Widget library', 'Tasks']) await expect(nav.getByRole('link', { name: gone, exact: true })).toHaveCount(0);
		await expect(nav.getByRole('link', { name: 'Chief of Staff', exact: true })).toHaveAttribute('aria-current', 'page');
		await nav.getByRole('link', { name: 'Ontology explorer', exact: true }).click();
		await expect(page).toHaveURL(/\/exploration/);
		await expect(nav.getByRole('link', { name: 'Ontology explorer', exact: true })).toHaveAttribute('aria-current', 'page');
	});

	test('a centred pill as tall as its icons, that opens over the page on hover and closes after', async ({ page }) => {
		await page.goto('/chat');
		await page.mouse.move(1000, 300);
		const nav = page.getByRole('navigation', { name: 'Main' });
		await expect(nav).toBeVisible();
		const main = page.locator('main').first();
		const before = (await nav.boundingBox())!;
		const mainX = (await main.boundingBox())?.x;
		expect(before.width).toBeLessThan(70);
		// centred on the left, with no collapse button
		const slot = (await nav.locator('xpath=..').boundingBox())!;
		expect(Math.abs(before.y + before.height / 2 - (slot.y + slot.height / 2))).toBeLessThan(4);
		await expect(nav.getByRole('button', { name: /sidebar/ })).toHaveCount(0);
		// no empty stretch: the last item ends near the bottom of the pill
		const last = (await nav.getByRole('link', { name: 'Ontology explorer' }).boundingBox())!;
		expect(before.y + before.height - (last.y + last.height)).toBeLessThan(30);
		// hover: opens with labels, over the page (the page does not move)
		await nav.getByRole('link', { name: 'Dashboards' }).hover();
		await expect.poll(async () => (await nav.boundingBox())!.width).toBeGreaterThan(200);
		await expect(nav.getByText('Automations')).toBeVisible();
		expect((await main.boundingBox())?.x).toBe(mainX);
		// leave: small again
		await page.mouse.move(1000, 300);
		await expect.poll(async () => (await nav.boundingBox())!.width).toBeLessThan(70);
	});

	test('on a phone: a glass tab bar at the bottom, More opens the rest, Catalog opens the data; no horizontal scroll', async ({ page }) => {
		await page.setViewportSize({ width: 375, height: 812 });
		await page.goto('/chat');
		const nav = page.getByRole('navigation', { name: 'Main' });
		await expect(nav).toBeVisible();
		const box = (await nav.boundingBox())!;
		expect(812 - (box.y + box.height)).toBeLessThan(40);
		await expect(nav.getByRole('link', { name: /Chief of Staff/ })).toHaveAttribute('aria-current', 'page');
		await nav.getByRole('button', { expanded: false }).click();
		const more = page.getByRole('dialog', { name: 'More' });
		await expect(more).toBeVisible();
		await more.getByRole('link', { name: 'Catalog' }).click();
		await expect(page).toHaveURL(/\/data/);
		const { sw, cw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
		expect(sw).toBeLessThanOrEqual(cw + 1);
	});
});

test('Tasks shows how many tasks wait for your review', async ({ page }) => {
	const counts = (await (await page.request.get('/api/agent-tasks?scope=mine')).json()).counts;
	await page.goto('/chat');
	const tasks = page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: /^Tasks/ });
	// the pill shows a dot; opened, the count
	await page.getByRole('navigation', { name: 'Main' }).hover();
	if (counts.in_review > 0) await expect(tasks.getByText(String(counts.in_review), { exact: true })).toBeVisible();
	else await expect(tasks.locator('.ff-nav-badge')).toHaveCount(0);
});
