// Screenshots of a screen change, before and after, at the three viewports of the design pipeline (CLAUDE.md,
// "Screenshots of every screen change"). Signed in as the test administrator (results/.auth.json from the e2e setup),
// or as a demo person with AS=<dev-login key> (e.g. AS=cvn_cfo for the Corvane CFO).
//
//   node shots.mjs ../docs/verification/2026-11-18-admin-tools before /admin/tools /dashboards
//   ... make the change, rebuild ...
//   node shots.mjs ../docs/verification/2026-11-18-admin-tools after /admin/tools /dashboards
//   cd .. && uv run python -m dev_tools.screen_compare docs/verification/2026-11-18-admin-tools
import { mkdirSync } from 'node:fs';
import { chromium } from '@playwright/test';

const [dir, label, ...routes] = process.argv.slice(2);
if (!dir || !['before', 'after'].includes(label) || routes.length === 0) {
	console.error('usage: node shots.mjs <dir> <before|after> <route> [route ...]');
	process.exit(2);
}
const base = process.env.ECL_URL ?? 'http://localhost:3000';
const SIZES = [['1440x900', 1440, 900], ['1280x760', 1280, 760], ['390x844', 390, 844]];
const slug = (r) => r.replace(/^\/+|\/+$/g, '').replace(/[^a-z0-9]+/gi, '-') || 'root';

mkdirSync(`${dir}/${label}`, { recursive: true });
const browser = await chromium.launch();
const context = await browser.newContext(process.env.AS ? {} : { storageState: 'results/.auth.json' });
if (process.env.AS) {
	const r = await context.request.post(`${base}/api/dev-login`, { data: { key: process.env.AS }, headers: { Origin: base } });
	if (!r.ok()) throw new Error(`dev-login ${process.env.AS}: ${r.status()}`);
}
await context.addCookies([{ name: 'ff_theme', value: process.env.THEME ?? 'light', url: base }]);
const page = await context.newPage();
for (const route of routes)
	for (const [size, width, height] of SIZES) {
		await page.setViewportSize({ width, height });
		await page.goto(base + route);
		// the app polls and prefetches, so the network may never go idle: wait a little, then take the picture
		await page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
		await page.evaluate(() => document.fonts.ready);
		await page.mouse.move(0, 0);
		await page.waitForTimeout(800);
		const file = `${dir}/${label}/${slug(route)}-${size}.png`;
		await page.screenshot({ path: file });
		console.log(file);
	}
await browser.close();
