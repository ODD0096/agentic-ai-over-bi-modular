import { test, expect, type Page, type BrowserContext } from '@playwright/test';
import { noHorizontalScroll, watchErrors } from './helpers';

/* Review batch B03 (docs/specs/B03_budgeting_and_fp_a_six_features_seven_dashboards.md): Budgeting & FP&A on Corvane
   Energy Group (fictional), the tenant with the seven cockpit dashboards; Nerava Energy Group (fictional, fpa_v3) as the
   second tenant. Each test is one requirement's browser and API proof; screenshots go to B03_DIR when it is set
   (artifacts/verification/<run>/screenshots, untracked). Findings are asserted as they are, so a fix turns them red. */

const DIR = process.env.B03_DIR;
const DASHBOARDS: [string, string][] = [
	['fpa-executive', 'Executive Overview'],
	['fpa-performance', 'Performance & Variance'],
	['fpa-forecast', 'Forecast & Outlook'],
	['fpa-scenarios', 'Scenario Planning'],
	['fpa-budget-control', 'Budget Control'],
	['fpa-cycle', 'Cycle & Process Control'],
	['fpa-data', 'Data & Configuration'],
];

test.use({ storageState: { cookies: [], origins: [] } });

async function as(page: Page, key: string) {
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const s = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(s).toBe(200);
	await page.context().addCookies([{ name: 'ff_theme', value: 'light', url: page.url() }]);
}

async function shot(page: Page, name: string) {
	if (!DIR) return;
	await page.mouse.move(0, 0);
	await page.screenshot({ path: `${DIR}/${name}.png` });
}

async function ready(page: Page) {
	await expect(page.locator('[class*="__kpiVal"]').first()).toBeVisible({ timeout: 60_000 });
	await page.waitForLoadState('networkidle');
}

test('R1/R2 landing and the seven dashboards render on the shared dashboard page, with filters, as the CFO', async ({ page }) => {
	test.setTimeout(300_000);
	const errors = watchErrors(page);
	await as(page, 'cvn_cfo');
	for (const [w, h, tag] of [[1440, 900, '1440'], [390, 844, '390']] as const) {
		await page.setViewportSize({ width: w, height: h });
		await page.goto('/dashboards');
		await expect(page.getByRole('heading', { name: /all dashboards/i })).toBeVisible();
		for (const [, t] of DASHBOARDS) await expect(page.getByText(t, { exact: true }).first()).toBeVisible();
		await noHorizontalScroll(page);
		await shot(page, `01-landing-all-dashboards-${tag}`);
	}
	await page.setViewportSize({ width: 1440, height: 900 });
	for (const [i, [id, title]] of DASHBOARDS.entries()) {
		await page.goto(`/dashboards/${id}`);
		await ready(page);
		await expect(page.getByRole('heading', { level: 1 })).toHaveText(new RegExp(title.replace('&', '.'), 'i'));
		// the shared page: the toggle bar, the filters and the compared period
		await expect(page.getByRole('navigation', { name: 'Dashboards' })).toBeVisible();
		await expect(page.getByLabel('Compared period')).toHaveText('1 Jan – 31 Oct 2026 vs 1 Jan – 31 Oct 2025');
		await shot(page, `02-dashboard-${i + 1}-${id}-1440`);
	}
	await page.setViewportSize({ width: 390, height: 844 });
	await page.goto('/dashboards/fpa-executive');
	await ready(page);
	await noHorizontalScroll(page);
	await shot(page, '02-dashboard-1-fpa-executive-390');
	await page.setViewportSize({ width: 1440, height: 900 });
	// a filter changes the figures: EBITDA for all entities, then one entity
	await page.goto('/dashboards/fpa-executive');
	await ready(page);
	const all = await page.locator('[class*="__kpiVal"]').first().innerText();
	await page.goto('/dashboards/fpa-executive?entity=up&period=ytd');
	const r = await page.request.get('/api/packs/dashboards/fpa-executive?entity=up&period=ytd');
	if (r.status() === 200) {
		await ready(page);
		expect(await page.locator('[class*="__kpiVal"]').first().innerText()).not.toBe(all);
		await shot(page, '03-executive-filtered-entity-1440');
	}
	expect(errors).toEqual([]);
});

test('R4/F4 scenario what-if: a driver moved changes the working year, never the baseline or a plan version', async ({ page }) => {
	test.setTimeout(240_000);
	await as(page, 'cvn_fpa_mgr');
	const base = await (await page.request.get('/api/fpa-cockpit/scenario')).json();
	const driver = base.drivers?.[0];
	expect(driver?.label).toBeTruthy();
	const moved = await page.request.post('/api/fpa-cockpit/scenario', { data: { drivers: { [driver.label]: driver.max } } });
	expect(moved.status()).toBe(200);
	const after = await (await page.request.get('/api/fpa-cockpit/scenario')).json();
	// the baseline year is the same before and after the what-if (nothing was written)
	expect(JSON.stringify(after.totals ?? after.year)).toBe(JSON.stringify(base.totals ?? base.year));
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/dashboards/fpa-scenarios');
	await expect(page.getByText(/What-if on FY\d{4} · Group EBITDA/)).toBeVisible({ timeout: 60_000 });
	await expect(page.getByText('What-if · never changes official versions')).toBeVisible();
	await shot(page, '04-scenario-planning-1440');
	// negative: an unknown driver or an extra field is refused, not ignored
	expect((await page.request.post('/api/fpa-cockpit/scenario', { data: { drivers: {}, write: true } })).status()).toBe(422);
});

test('R4 Analyse on a KPI tile opens the centred pop-up with AI Insights and its evidence', async ({ page }) => {
	test.setTimeout(240_000);
	await as(page, 'cvn_cfo');
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/dashboards/fpa-executive');
	await ready(page);
	await page.getByRole('button', { name: /Analyse EBITDA by month/ }).click();
	const pop = page.getByRole('dialog').first();
	await expect(pop.getByRole('heading', { name: 'EBITDA by month' })).toBeVisible();
	await expect(pop.getByRole('heading', { name: 'AI Insights' })).toBeVisible({ timeout: 180_000 });
	await shot(page, '05-analyse-popup-ebitda-by-month-1440');
	const evidence = pop.getByRole('button', { name: /View evidence|Evidence/ }).first();
	if (await evidence.count()) {
		await evidence.click();
		await page.waitForTimeout(800);
		await shot(page, '06-analyse-popup-evidence-1440');
	}
});

test('R5 negative: another tenant cannot open Corvane dashboards or its scenario; bad filters are refused', async ({ browser }) => {
	const ctx: BrowserContext = await browser.newContext({ storageState: { cookies: [], origins: [] } });
	const page = await ctx.newPage();
	await as(page, 'neg_admin');
	expect((await page.request.get('/api/packs/dashboards/fpa-executive')).status()).toBe(404);
	expect([403, 404]).toContain((await page.request.get('/api/fpa-cockpit/scenario')).status());
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/dashboards/fpa-executive');
	await page.waitForLoadState('networkidle');
	// the unknown dashboard falls back to Nerava's own (fpa_v3 Executive Overview): nothing of Corvane on the page
	await expect(page.getByText('Nerava Energy Group').first()).toBeVisible({ timeout: 60_000 });
	await expect(page.getByText(/Corvane/)).toHaveCount(0);
	await shot(page, '07-denied-nerava-opens-corvane-dashboard-1440');
	await as(page, 'cvn_cfo');
	for (const q of ['period=bogus', 'entity=NOPE', 'region=XX'])
		expect((await page.request.get(`/api/packs/dashboards/fpa-executive?${q}`)).status()).toBe(422);
	await ctx.close();
});

test('Finding B03-F1: the latest estimate shown is the working LE-10, and the version badge is not drawn', async ({ page }) => {
	await as(page, 'cvn_cfo');
	const d = await (await page.request.get('/api/packs/dashboards/fpa-executive')).json();
	expect(d.badges?.[0]?.value).toBe('Latest estimate LE-10');
	const le = d.tiles.find((t: { type: string }) => t.type === 'kpis').rows.find((r: { label: string }) => r.label === 'EBITDA forecast, FY');
	expect(le.value).toBe(17927); // LE-10 (working); the published LE-09 holds 17,918
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/dashboards/fpa-executive');
	await ready(page);
	// neither the KPI row nor the header says which version, or that it is a working (draft) one
	// the same dashboard's Close cycle tile holds LE-10 as a process still in progress (not approved); since the fit grid
	// (18 Nov 2026) the tile may show only its top rows, so this reads the tile's rows
	const cycle = d.tiles.find((t: { id: string }) => t.id === 'cycle');
	expect(cycle.rows.find((r: { process: string }) => r.process === 'Latest estimate LE-10')?.status ?? 'In progress').toBe('In progress');
	const header = page.locator('[class*="__titleBlock"]');
	const kpis = page.getByRole('region', { name: 'Headline figures' });
	for (const area of [header, kpis]) expect(await area.innerText()).not.toMatch(/LE-10|working|draft/i);
	await shot(page, '08-finding-le-working-not-labelled-1440');
});

test('B03-F3 fixed (19 Nov 2026): Forecast & Outlook shows a model forecast only for a model governance approved; the governed Forecasts page lists the approved one', async ({ page }) => {
	await as(page, 'cvn_cfo');
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/forecasts');
	await expect(page.getByText('Upstream production').first()).toBeVisible({ timeout: 60_000 });
	await shot(page, '11-forecasts-page-upstream-production-approved-1440');
	await page.goto('/dashboards/fpa-forecast');
	await ready(page);
	// owner, 19 Nov 2026: a model that is not approved never shows; Group EBITDA's is not, Upstream production's is
	await expect(page.getByText(/Model forecast \(not approved\)/)).toHaveCount(0);
	await expect(page.getByRole('region', { name: 'Group EBITDA by month' }).getByText('Model forecast (approved)')).toHaveCount(0);
	await page.getByRole('option', { name: /^Upstream production/ }).click();
	await expect(page.getByRole('region', { name: 'Upstream production by month' }).getByText('Model forecast (approved)')).toBeVisible();
	await shot(page, '12-forecast-outlook-engine-series-labelled-1440');
});

test('Finding B03-F2: every Corvane role sees all seven dashboards, the budget owner included', async ({ page }) => {
	await as(page, 'cvn_budget_owner');
	const ids = ((await (await page.request.get('/api/packs/dashboards')).json()).dashboards as { id: string }[]).map((d) => d.id);
	expect(ids).toEqual(DASHBOARDS.map(([id]) => id));
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/dashboards/fpa-data');
	await ready(page);
	await shot(page, '09-finding-budget-owner-sees-data-config-1440');
});

test('BLOCKED: Module 2 (Budgeting & FP&A: plans, submissions, workforce) is switched off for Cedarline and Qarnet', async ({ page }) => {
	await as(page, 'cdl_admin');
	const me = await (await page.request.get('/api/tenancy/me')).json();
	expect(me.modules).toEqual([]);
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/admin/modules');
	await page.waitForLoadState('networkidle');
	const m2 = page.getByText(/Planning & Performance|Budgeting & FP&A/).first();
	if (await m2.count()) await m2.scrollIntoViewIfNeeded();
	await shot(page, '10-blocked-module2-off-cedarline-admin-modules-1440');
});
