// The widget pop-ups before and after a change: Home's Edit widgets and a person's own dashboard's "+ Add a widget".
// Uses (or makes once) the Corvane CFO's own dashboard "Widget picker check".
//   node shoot-picker.mjs <dir> <before|after>
import { mkdirSync } from 'node:fs';
import { chromium } from '@playwright/test';

const [dir, label] = process.argv.slice(2);
const base = process.env.ECL_URL ?? 'http://localhost:3000';
const AS = process.env.AS ?? 'cvn_cfo';
mkdirSync(`${dir}/${label}`, { recursive: true });
const browser = await browser_();
async function browser_() { return chromium.launch(); }
const context = await browser.newContext();
await context.request.post(`${base}/api/dev-login`, { data: { key: AS }, headers: { Origin: base } });
await context.addCookies([{ name: 'ff_theme', value: 'light', url: base }]);
const list = await (await context.request.get(`${base}/api/packs/custom-dashboards`)).json();
let dash = list.dashboards.find((d) => d.title === 'Widget picker check');
if (!dash)
	dash = await (await context.request.post(`${base}/api/packs/custom-dashboards`, { data: { title: 'Widget picker check' }, headers: { Origin: base } })).json();
const page = await context.newPage();
for (const [size, width, height] of [['1440x900', 1440, 900], ['390x844', 390, 844]]) {
	await page.setViewportSize({ width, height });
	await page.goto(`${base}/home`);
	await page.waitForLoadState('networkidle');
	await page.getByRole('button', { name: 'Edit widgets' }).click({ force: true });
	await page.waitForTimeout(1500);
	await page.mouse.move(0, 0);
	await page.screenshot({ path: `${dir}/${label}/home-widgets-${size}.png` });
	await page.goto(`${base}/dashboards/mine/${dash.id}?edit=1`);
	await page.waitForLoadState('networkidle');
	await page.getByRole('button', { name: /Add a widget/ }).first().click();
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(2500);
	await page.mouse.move(0, 0);
	await page.screenshot({ path: `${dir}/${label}/dashboard-widgets-${size}.png` });
	console.log(size);
}
await browser.close();
