import { test, expect, type Page } from '@playwright/test';

/* One page frame (owner decision, 18 Nov 2026): every screen under the top bar puts its first heading the same
   distance below the top bar and its content the same distance from the nav rail (--ff-page-top, --ff-page-x in
   app/globals.css). Home's column titles sit 4px inside their cards, hence the small tolerance. The Morning brief's
   "Edit the prompt" shows only while the pointer is on the card. Signed in as the Corvane CFO. */

const ROUTES = ['/home', '/dashboards', '/dashboards/fpa-executive', '/work', '/projects', '/personalize', '/reports', '/tasks'];

test.use({ storageState: { cookies: [], origins: [] } });

async function signIn(page: Page) {
	await page.goto('/login');
	const s = await page.evaluate(
		async () => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: 'cvn_cfo' }) })).status,
	);
	expect(s).toBe(200);
}

/** The first visible heading's distance below the top bar and from the left of the content area. */
const offsets = (page: Page) =>
	page.evaluate(() => {
		const bar = document.querySelector('header')!.getBoundingClientRect().bottom;
		const main = document.querySelector('body .flex.min-h-0.flex-1 > div.min-w-0')!;
		const left = main.getBoundingClientRect().left;
		const h = [...main.querySelectorAll('h1, h2')].find((e) => e.getBoundingClientRect().height > 0)!;
		const r = h.getBoundingClientRect();
		return { top: Math.round(r.top - bar), left: Math.round(r.left - left) };
	});

test('every screen has the same distance to the top bar and the screen edge', async ({ page }) => {
	test.setTimeout(240_000);
	await signIn(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	const seen: Record<string, { top: number; left: number }> = {};
	for (const r of ROUTES) {
		await page.goto(r);
		await page.waitForLoadState('networkidle');
		seen[r] = await offsets(page);
	}
	const ref = seen['/dashboards'];
	for (const [r, o] of Object.entries(seen)) {
		expect.soft(Math.abs(o.left - ref.left), `${r} left ${o.left} vs ${ref.left}`).toBeLessThanOrEqual(5);
		expect.soft(Math.abs(o.top - ref.top), `${r} top ${o.top} vs ${ref.top}`).toBeLessThanOrEqual(5);
	}
});

test('Edit the prompt appears only while the pointer is on the Morning brief', async ({ page }) => {
	await signIn(page);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/home');
	const link = page.getByRole('link', { name: 'Edit the prompt' });
	await page.mouse.move(0, 0);
	await expect(link).toHaveCSS('opacity', '0');
	await page.getByRole('heading', { name: /No brief yet today|Your brief for/ }).hover();
	await expect(link).toHaveCSS('opacity', '1');
	await expect(link).toHaveAttribute('href', '/personalize#brief');
});
