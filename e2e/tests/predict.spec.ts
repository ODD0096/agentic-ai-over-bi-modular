import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* Predictive Intelligence on the synthetic Azirra tenant, seeded by dev_tools/seed_azirra_predict.py: an approved produced
   water forecast in production, published as widgets, and a revenue
   forecast that is submitted but blocked. Site power is a second model in production. Governance is enforced
   by the API; the screens show only what each person may do. */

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

// the studio's steps follow one prediction (?p=<spec id>): the newest specification with this name
const specId = async (page: Page, name: string): Promise<number> => {
	const specs = (await page.evaluate(async () => (await fetch('/api/predict/specs')).json())) as { id: number; name: string }[];
	const s = specs.find((x) => x.name === name);
	expect(s, `a specification named ${name}`).toBeTruthy();
	return s!.id;
};

test('the business owner sees the approved forecast and its drivers, and nothing exploratory', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra_owner');
	await page.goto('/forecasts');
	const catalog = page.getByRole('navigation', { name: 'Forecast catalog' });
	await expect(catalog.getByRole('button', { name: /Produced water forecast/ })).toBeVisible();
	// only approved forecasts in production are listed, so they carry no status label; no pinned widgets on this page
	await expect(catalog.getByRole('button', { name: /Revenue forecast/ })).toHaveCount(0);
	await expect(page.getByRole('article', { name: /^Forecast widget:/ })).toHaveCount(0);
	const summary = page.getByRole('region', { name: 'Forecast summary' });
	await expect(summary).toContainText('80% interval');
	await expect(summary).toContainText(/authorised by hala\.nasser/);
	await expect(page.getByRole('img', { name: 'Forecast with intervals' }).last()).toBeVisible();
	await expect(page.getByRole('link', { name: 'Ask in chat →' })).toHaveAttribute('href', /\/chat\?ask=/);
	const sixMonths = (await summary.textContent())?.match(/Expected, (\d+ \w+ \d{4})/)?.[1];
	await page.getByRole('radio', { name: '3 months' }).click();
	await expect(summary).toContainText(/Expected, \d+ \w+ \d{4}/);
	await expect(summary).not.toContainText(`Expected, ${sixMonths}`);
	await page.getByRole('button', { name: 'Drivers', exact: true }).click();
	// the Drivers tab: three cards on this run's stored explanation (predict-drivers.spec.ts goes further)
	const drivers = page.getByRole('region', { name: 'Drivers' });
	await expect(drivers.getByRole('region', { name: 'What drives this forecast?' })).toBeVisible({ timeout: 120_000 });
	await expect(drivers.getByRole('region', { name: 'Why this forecast?' }).getByRole('note')).toContainText('adds up');
	await page.getByRole('button', { name: 'Model', exact: true }).click();
	await expect(page.getByText('Rolling backtest')).toBeVisible();
	expect(errors, errors.join('\n')).toEqual([]);
});

test('the admin console splits building predictions from governance and monitoring', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto('/admin');
	await expect(page).toHaveTitle(/^Frontier Finance/);
	const menu = page.getByRole('navigation', { name: 'Admin sections' });
	await expect(menu.getByText('Predictions', { exact: true })).toBeVisible();
	await menu.getByRole('link', { name: 'New predictions' }).click();
	await expect(page).toHaveURL(/\/settings\/predictive$/);
	await expect(page.getByRole('region', { name: 'Set your forecasting thresholds' })).toBeVisible();
	const rail = page.getByRole('navigation', { name: 'Forecast lifecycle' });
	// as in the reference: the lifecycle, and the model lab folded into one entry until it is opened
	await expect(rail.getByRole('button')).toHaveText([
		'Overview', 'Ontology scan01', 'Configure02', 'Test & drivers03', 'Approvals04', 'Publish & place05', 'Live & monitor',
		'Advanced model lab›',
	]);
	await rail.getByRole('button', { name: /Advanced model lab/ }).click();
	await expect(rail.getByRole('button', { name: 'Model passports' })).toHaveAttribute('aria-current', 'page');
	await expect(rail.getByRole('button', { name: 'Runs & MLflow' })).toBeVisible();
	// the steps are listed once, in the rail: Quick Help has no second list of stages (owner, 19 Nov 2026)
	await expect(page.getByRole('list', { name: 'End-to-end lifecycle' })).toHaveCount(0);
	await rail.getByRole('button', { name: 'Live & monitor' }).click();
	await expect(rail.getByRole('button', { name: 'Live & monitor' })).toHaveAttribute('aria-current', 'page');
	const areas = page.getByRole('navigation', { name: 'Model work areas' });
	await menu.getByRole('link', { name: 'Governance and monitoring' }).click();
	await expect(page).toHaveURL(/\/settings\/predictive\/governance/);
	await expect(areas.getByRole('button')).toHaveText(['Governance', 'Monitoring', 'Runs & registry', 'Widgets', 'People & audit']);
	await expect(menu.getByRole('link', { name: 'Governance and monitoring' })).toHaveAttribute('aria-current', 'page');
	await expect(page.locator('body')).not.toContainText('ECL Narrator');
	expect(errors, errors.join('\n')).toEqual([]);
});

test('experiments show the driver analysis and the training data; reasons are asked in the app', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto(`/settings/predictive?tab=experiments&p=${await specId(page, 'Produced water forecast')}`);
	const exp = page.getByRole('region', { name: /Produced water forecast: AutoML experiment/ });
	await expect(exp).toContainText('baseline');
	await expect(exp).toContainText('Lag-feature gradient boosting');
	// the driver analysis is one row of sub-tabs, opening on the impact waterfall (reference, 19 Nov 2026)
	const drv = exp.getByRole('region', { name: 'Driver analysis', exact: true });
	await expect(drv.getByRole('tablist', { name: 'Driver analysis views' }).getByRole('tab')).toHaveText(['Impact waterfall', 'Driver timeline', 'Relationships', 'Driver sources', 'Training data', '04 External datasets', 'Compare models']);
	await expect(drv.getByRole('img', { name: 'Impact on the forecast' })).toBeVisible();
	await drv.getByRole('tab', { name: 'Compare models' }).click();
	await expect(drv.getByRole('table')).toContainText('baseline');
	await drv.getByRole('tab', { name: 'Training data' }).click();
	await expect(exp.getByRole('img', { name: 'Training data by month' })).toBeVisible();
	await expect(exp).toContainText('Quality gate');
	await expect(exp.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', /\/csv$/);
	// discovery pre-tests every forecast: a feasible card states the model that met the criteria
	await page.goto('/settings/predictive?tab=discover');
	const opp = page.getByRole('list', { name: 'Prediction opportunities' });
	// every forecast card states its pre-test against the baseline (which ones are still open depends on the demo)
	await expect(opp.getByText(/vs [\d.]+% baseline/).first()).toBeVisible();
	// a decision asks its reason in an in-app dialog, never the browser's prompt()
	let prompted = false;
	page.on('dialog', async (d) => ((prompted = true), d.dismiss()));
	await page.goto('/settings/predictive?tab=discover');
	// no details pop-up (owner, 19 Nov 2026): a card opens 02 Configure, where Dismiss asks its reason
	await expect(page.getByRole('button', { name: 'Details', exact: true })).toHaveCount(0);
	const configure = page.getByRole('list', { name: 'Prediction opportunities' }).getByRole('button', { name: /^Configure: / }).first();
	if (await configure.count()) {
		await configure.click();
		await expect(page).toHaveURL(/tab=configure&c=\d+/);
		await expect(page.getByRole('region', { name: 'Forecast profile' })).toContainText('months of history');
		await page.getByRole('button', { name: 'Dismiss', exact: true }).click();
		const dlg = page.getByRole('dialog', { name: /Dismiss/ });
		await expect(dlg).toBeVisible();
		await expect(dlg.getByRole('button', { name: 'Dismiss' })).toBeDisabled();
		await dlg.getByRole('button', { name: 'Cancel' }).click();
		await expect(dlg).toHaveCount(0);
	}
	expect(prompted).toBe(false);
	expect(errors, errors.join('\n')).toEqual([]);
});

test('governance shows deployed models with filters; approvals explain criteria, the override and the next step', async ({ page }) => {
	await as(page, 'azirra');
	await page.goto('/settings/predictive/governance?tab=governance');
	const models = page.getByRole('list', { name: 'Models in production' });
	const water = models.getByRole('listitem', { name: /Produced water forecast/ }).first();
	await expect(water).toContainText(/(\d) of \1 met/);
	await expect(models.getByRole('listitem', { name: /Revenue forecast/ })).toHaveCount(0);
	// filters: business unit, then prediction variable
	await page.getByRole('combobox', { name: 'Business unit' }).selectOption('Commercial');
	await expect(water).toHaveCount(0);
	await page.getByRole('combobox', { name: 'Business unit' }).selectOption('Field Operations');
	await expect(page.getByRole('combobox', { name: 'Prediction variable' }).locator('option', { hasText: 'water_bbl' })).toHaveCount(1);
	const pvar = page.getByRole('combobox', { name: 'Prediction variable' });
	await pvar.selectOption((await pvar.locator('option', { hasText: 'water_bbl' }).getAttribute('value'))!);
	await expect(page).toHaveURL(/var=water_bbl/);
	await expect(page).toHaveURL(/bu=Field/);
	await expect(models.getByRole('listitem', { name: /Produced water forecast/ }).first()).toBeVisible();
	// models still in approval live under New predictions
	await page.goto(`/settings/predictive?tab=approvals&p=${await specId(page, 'Revenue forecast')}`);
	await page
		.getByRole('list', { name: 'Models awaiting approval' })
		.getByRole('listitem', { name: /Revenue forecast/ })
		.first()
		.getByRole('button', { name: 'Approval center', exact: true })
		.click();
	const center = page.getByRole('region', { name: 'Model approval center' });
	await expect(center).toContainText('blocked');
	await expect(center).toContainText('not met');
	await expect(center.getByRole('note', { name: 'Next step' })).toContainText('An administrator');
	const crit = center.getByRole('list', { name: 'Acceptance criteria' });
	await crit.locator('summary').filter({ hasText: 'not met' }).first().click();
	await expect(crit).toContainText('Why it is not met');
	await expect(crit.getByRole('button', { name: 'Override this criterion' }).first()).toBeDisabled();
	await expect(center.getByRole('button', { name: 'Record validation' })).toHaveCount(0);
	await expect(center.getByRole('button', { name: 'Authorise production' })).toHaveCount(0);
	await page.goto('/settings/predictive/governance?tab=people');
	await expect(page.getByRole('region', { name: 'Audit trail' })).toContainText(/\d{4}, \d{2}:\d{2}/);
});

// Open (18 Nov 2026): the audit trail shows the 200 most recent events (GET /api/predict/audit), and reads of a
// forecast are events too, so decisions such as "production authorised" drop out of view once enough reads follow
// them (Azirra: 690 events, 291 reads). Whether decisions get their own view or reads are left out is a product choice.
test.fixme('the audit trail keeps decisions in view: production authorised', async ({ page }) => {
	await as(page, 'azirra');
	await page.goto('/settings/predictive/governance?tab=people');
	await expect(page.getByRole('region', { name: 'Audit trail' })).toContainText('production authorised');
});

test('run tracking lists the MLflow runs, compares them and opens a run', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto('/settings/predictive/governance?tab=runs');
	const runs = page.getByRole('region', { name: 'Tracked runs' });
	await expect(runs.locator('tbody tr').first()).toBeVisible();
	await expect(page.getByRole('region', { name: 'Metric comparison' })).toContainText('Rolling WAPE');
	await runs.locator('tbody tr').first().getByRole('button').click();
	const run = page.getByRole('dialog', { name: /^Run / });
	await expect(run).toContainText('Parameters');
	await expect(run).toContainText('Artifacts');
	expect(errors, errors.join('\n')).toEqual([]);
});

test('MLflow behind one governance screen: the registry, the runs and a model\'s training run, no MLflow screen', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto('/settings/predictive/governance?tab=runs');
	await expect(page.getByRole('region', { name: 'Tracking' })).toContainText('demo-mena-energy-001', { timeout: 120_000 });
	const registry = page.getByRole('region', { name: 'Model registry' });
	await expect(registry.getByRole('listitem', { name: /Produced water forecast/ })).toContainText('production: v');
	await expect(page.locator('iframe')).toHaveCount(0);
	// a model card's training run opens in Frontier Finance's own run view
	await page.goto('/settings/predictive/governance?tab=governance');
	await page.getByRole('list', { name: 'Models in production' }).getByRole('listitem', { name: /Produced water forecast/ }).first()
		.getByRole('link', { name: 'Training run' }).click();
	await expect(page).toHaveURL(/tab=runs&run=\w+/);
	await expect(page.getByRole('dialog', { name: /^Run / })).toContainText('Parameters');
	// MLflow has no screen of its own in the product
	expect((await page.request.get('/mlflow/')).status()).not.toBe(200);
	expect(errors, errors.join('\n')).toEqual([]);
});

test('an administrator previews and publishes forecast widgets; people see them on the Forecasts page', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto('/settings/predictive/governance?tab=widgets');
	const preview = page.getByRole('region', { name: 'Widget preview' });
	await expect(preview.getByRole('article')).toBeVisible();
	await page.getByRole('radio', { name: /Monthly table/ }).click();
	await expect(preview.getByRole('table')).toBeVisible();
	await expect(page.getByRole('region', { name: 'Published widgets' })).toContainText('Produced water outlook');
	// the new widget kinds preview too
	for (const k of ['Monthly bars', 'Change', 'Expected range', 'Next three months']) {
		await page.getByRole('radio', { name: new RegExp(k) }).click();
		await expect(preview.getByRole('article')).toBeVisible();
	}
	// the Forecasts page lists the approved forecasts themselves, no pinned widgets; nor do dashboards or the chat home
	await as(page, 'azirra_owner');
	await page.goto('/forecasts');
	await expect(page.getByRole('navigation', { name: 'Forecast catalog' }).getByRole('button', { name: /Produced water forecast/ })).toBeVisible();
	await expect(page.getByRole('article', { name: /^Forecast widget:/ })).toHaveCount(0);
	await page.goto('/dashboards');
	await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
	await expect(page.getByText('Approved forecasts')).toHaveCount(0);
	await page.goto('/chat');
	await expect(page.getByRole('link', { name: /Forecast widget/ })).toHaveCount(0);
	expect(errors, errors.join('\n')).toEqual([]);
});

test('the rules hold in the API: separation of duties, overrides, blocked deploy, other organisations', async ({ page }) => {
	await as(page, 'azirra');
	const models = await (await page.request.get('/api/predict/models')).json();
	const revenue = models.find((m: { spec: string; status: string }) => m.spec === 'Revenue forecast' && m.status === 'submitted');
	expect(revenue).toBeTruthy();
	expect((await page.request.post(`/api/predict/models/${revenue.id}/validate`, { data: { checklist: [], conclusion: 'pass', reason: 'Looks fine to me.' } })).status()).toBe(403);
	await as(page, 'azirra_approver');
	const deploy = await page.request.post(`/api/predict/models/${revenue.id}/deploy`, { data: { reason: 'Trying to go live early.' } });
	expect(deploy.status()).toBe(409);
	expect((await deploy.json()).detail).toMatch(/blocked/);
	// only an administrator overrides a criterion
	const crit = revenue.acceptance.criteria.find((c: { pass: boolean }) => !c.pass).criterion;
	expect((await page.request.post(`/api/predict/models/${revenue.id}/override`, { data: { criterion: crit, reason: 'Approver trying to override.' } })).status()).toBe(403);
	// widgets are published by administrators only
	expect((await page.request.post('/api/predict/insights/widgets', { data: { spec_id: revenue.spec_id, kind: 'kpi', title: 'Nope', horizon: 1, placements: ['home'], reason: 'Approver trying to publish.' } })).status()).toBe(403);
	await as(page, 'azirra_owner');
	const specs = await (await page.request.get('/api/predict/specs')).json();
	const revSpec = specs.find((s: { name: string }) => s.name === 'Revenue forecast');
	expect((await page.request.post(`/api/predict/specs/${revSpec.id}/forecast`, { data: { model_version_id: revenue.id } })).status()).toBe(403);
	expect((await page.request.get('/api/predict/insights/runs')).status()).toBe(403);
	await as(page, 'admin');
	expect((await page.request.get(`/api/predict/forecasts/${revSpec.id}`)).status()).toBe(422);
	expect((await page.request.get(`/api/predict/insights/models/${revenue.id}/drivers`)).status()).toBe(404);
	const bankModels = await (await page.request.get('/api/predict/models')).json();
	expect(bankModels.every((m: { spec: string }) => !['Revenue forecast', 'Produced water forecast', 'Oil production forecast'].includes(m.spec))).toBe(true);
});

test('at 375 px the forecast and governance screens have no horizontal scroll', async ({ page }) => {
	await as(page, 'azirra');
	await page.setViewportSize({ width: 375, height: 812 });
	for (const url of ['/forecasts', '/settings/predictive/governance?tab=governance', '/settings/predictive/governance?tab=widgets', '/settings/predictive?tab=experiments', '/settings/predictive?tab=discover', '/settings/predictive?tab=approvals']) {
		await page.goto(url);
		// the page is drawn when its title is; some pages keep a request open (polling), so not 'networkidle'
		await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible({ timeout: 60_000 });
		await page.waitForTimeout(800);
		const { sw, cw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
		expect(sw, url).toBeLessThanOrEqual(cw + 1);
	}
});

test('the quality policy is edited on the landing screen, saved as a version with a reason, and checked by the API', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto('/settings/predictive');
	// the V3 studio: a lifecycle rail, the policy on the Overview, Quick Help on the screen at hand
	await expect(page.getByRole('navigation', { name: 'Forecast lifecycle' }).getByRole('button', { name: 'Overview' })).toHaveAttribute('aria-current', 'page');
	await expect(page.getByRole('complementary', { name: 'Quick help' }).getByRole('region', { name: 'On this screen' })).toBeVisible();
	const card = page.getByRole('region', { name: 'Set your forecasting thresholds' });
	await expect(card.getByLabel(/^Recommended history/)).toBeVisible();
	await expect(card.getByLabel(/^Max top-1 dependence/)).toBeVisible();
	await expect(card.getByLabel(/^Data freshness/)).toHaveCount(0);
	await card.getByRole('button', { name: 'Advanced policy' }).click();
	await expect(card.getByLabel(/^Data freshness/)).toBeVisible();
	// the API refuses an out-of-range value and a stale version, whatever the screen allows
	const pol = await page.evaluate(async () => (await fetch('/api/predict/policy')).json());
	const put = (body: unknown) =>
		page.evaluate(async (b) => (await fetch('/api/predict/policy', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) })).status, body);
	expect(await put({ policy: { ...pol.policy, max_abs_bias: 0.9 }, reason: 'Out of range on purpose', expected_version: pol.version })).toBe(422);
	expect(await put({ policy: { ...pol.policy, max_abs_bias: 0.07 }, reason: 'Stale editor on purpose', expected_version: pol.version + 5 })).toBe(409);
	// a save through the screen asks its reason in the app and makes a new version
	const bias = card.getByLabel(/^Maximum absolute bias/);
	const next = Number(await bias.inputValue()) === 7 ? '6' : '7';
	await bias.fill(next);
	await card.getByRole('button', { name: 'Save policy' }).click();
	const dlg = page.getByRole('dialog');
	await dlg.getByRole('textbox').fill('E2E: tighter bias for the budget cycle');
	await dlg.getByRole('button', { name: 'Save new version' }).click();
	await expect(card).toContainText(`Version ${pol.version + 1}`);
	await expect(bias).toHaveValue(next);
	// put the demo back on the policy it started from (a new version: history is never rewritten)
	const now = await page.evaluate(async () => (await fetch('/api/predict/policy')).json());
	expect(await put({ policy: pol.policy, reason: 'E2E: back to the policy before the test', expected_version: now.version })).toBe(200);
	// the 422 and 409 above were asked for on purpose
	const unexpected = errors.filter((e) => !/^(422|409) PUT \/api\/predict\/policy$/.test(e));
	expect(unexpected, unexpected.join('\n')).toEqual([]);
});

test('Test & drivers shows the model risk checks with value, limit, basis and status, from the API', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	// the API: every non-baseline version carries the five checks; statistical models have no driver dependence
	const exps = await page.evaluate(async () => (await fetch('/api/predict/experiments')).json());
	const done = (exps as { id: number; spec_id: number; status: string }[]).find((e) => e.status === 'done');
	expect(done).toBeTruthy();
	type Check = { check: string; status: string; value: number | null; limit: number | null; basis?: string };
	type Row = { engine: string; is_baseline: boolean; risk: Check[]; risk_recorded: boolean; acceptance: { criteria: { criterion: string; pass: boolean }[] } };
	const models: Row[] = await page.evaluate(async (id) => (await fetch(`/api/predict/experiments/${id}/models`)).json(), done!.id);
	expect(models.length).toBeGreaterThan(0);
	for (const m of models) {
		expect(m.risk.map((c) => c.check)).toEqual(['overfitting', 'origin_stability', 'segment_bias', 'top1_dependence', 'top2_dependence', 'leakage']);
		for (const c of m.risk) {
			expect(['pass', 'review', 'not_measured', 'na']).toContain(c.status);
			// a missing measurement is never a pass
			if (c.value === null) expect(c.status).not.toBe('pass');
		}
		if (['auto_ets', 'auto_arima', 'auto_theta', 'naive', 'seasonal_naive'].includes(m.engine))
			expect(m.risk.find((c) => c.check === 'top1_dependence')!.status).toBe('na');
		// recorded at training: a review fails its acceptance criterion
		if (m.risk_recorded && !m.is_baseline) {
			const review = m.risk.filter((c) => c.status === 'review').length;
			const riskFails = m.acceptance.criteria.filter((c) => /policy|stable across/.test(c.criterion) && !c.pass).length;
			expect(riskFails).toBe(review);
		}
	}
	// the screen, following that experiment's prediction
	await page.goto(`/settings/predictive?tab=experiments&p=${done!.spec_id}`);
	const panel = page.getByRole('region', { name: 'Could this model mislead?' }).first();
	await expect(panel).toBeVisible();
	const cards = panel.getByRole('article');
	await expect(cards).toHaveCount(6);
	for (const label of ['Overfitting gap', 'Origin stability', 'Bias by segment', 'Top-1 dependence', 'Top-2 dependence', 'Leakage & time availability'])
		await expect(panel.getByText(label, { exact: true })).toBeVisible();
	await expect(panel).toContainText(/Limit ≤/);
	await expect(panel).toContainText('Rolling one-step WAPE minus');
	// another candidate: the cards follow the pressed one
	const pick = panel.getByRole('group', { name: 'Candidate model' }).getByRole('button');
	if ((await pick.count()) > 1) {
		await pick.nth(1).click();
		await expect(pick.nth(1)).toHaveAttribute('aria-pressed', 'true');
	}
	// the segments open in place
	await panel.getByRole('button', { name: /All \d+ segments/ }).click();
	await expect(panel.getByText(/Q\d target months/).first()).toBeVisible();
	// the run log is folded to its last step and opens on request
	const log = page.getByRole('button', { name: /Show the run log \(\d+ steps\)/ }).first();
	await log.click();
	await expect(page.getByRole('button', { name: 'Hide the run log' }).first()).toBeVisible();
	expect(errors, errors.join('\n')).toEqual([]);
});

test('Test & drivers shows where each input comes from: connector, database, schema, table and column from the catalog', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	const exps = (await page.evaluate(async () => (await fetch('/api/predict/experiments')).json())) as { id: number; spec_id: number; status: string }[];
	const done = exps.find((e) => e.status === 'done')!;
	const models = (await page.evaluate(async (id) => (await fetch(`/api/predict/experiments/${id}/models`)).json(), done.id)) as { id: number; is_baseline: boolean }[];
	const m = models.find((x) => !x.is_baseline)!;
	type In = { role: string; label: string; connector: { type: string } | null; database: string; schema: string; table: string; column: string | null; found: Record<string, boolean>; share: number | null };
	const lin = (await page.evaluate(async (id) => (await fetch(`/api/predict/models/${id}/lineage`)).json(), m.id)) as { model: { id: number; data_version: string }; inputs: In[]; redacted: boolean };
	expect(lin.model.id).toBe(m.id);
	expect(lin.redacted).toBe(false);
	expect(lin.inputs[0].role).toBe('target');
	for (const x of lin.inputs) {
		expect(x.connector?.type).toBeTruthy();
		expect(x.database && x.schema && x.table).toBeTruthy();
		// what the model trained on is still in the catalog
		expect(x.found.table && x.found.column).toBe(true);
	}
	// another organisation's version is not readable
	expect((await page.request.get('/api/predict/models/999999999/lineage')).status()).toBe(422);
	// the screen: the Driver sources tab, one compact card per input with its path on one line
	await page.goto(`/settings/predictive?tab=experiments&p=${done.spec_id}`);
	await page.getByRole('region', { name: 'Driver analysis', exact: true }).first().getByRole('tab', { name: 'Driver sources' }).click();
	const panel = page.getByRole('region', { name: 'Where does each input come from?' }).first();
	await expect(panel.getByRole('listitem').first()).toBeVisible();
	const target = lin.inputs[0];
	const path = panel.getByLabel(`Source of ${target.label}`).first();
	for (const part of [target.connector!.type, target.database!, target.table!]) await expect(path).toContainText(part);
	await expect(panel.getByRole('listitem').first()).toContainText('In the catalog');
	await expect(panel).not.toContainText('Not found in the catalog');
	expect(errors, errors.join('\n')).toEqual([]);
});

test('the studio steps have their own headline and appear once, in the rail; Test & drivers opens on the model summary; Quick Help defines its terms', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto('/settings/predictive?tab=experiments');
	await expect(page.getByRole('heading', { level: 1, name: 'See the model. Understand its drivers.' })).toBeVisible();
	// the steps appear once: no second row of the same stages above the content (owner, 19 Nov 2026)
	await expect(page.getByRole('navigation', { name: 'Steps to a published forecast' })).toHaveCount(0);
	const ribbon = page.getByRole('navigation', { name: 'Forecast lifecycle' });
	await expect(ribbon.getByRole('button', { name: /Test & drivers/ })).toHaveAttribute('aria-current', 'page');
	// the steps follow one prediction: its picker, each step's state from the API, where it stands
	const picker = page.getByRole('combobox', { name: 'Prediction the steps follow' });
	await expect(picker).not.toHaveValue('');
	const sel = Number(await picker.inputValue());
	const prog = (await page.evaluate(async (id) => (await fetch(`/api/predict/specs/${id}/progress`)).json(), sel)) as { steps: { tab: string; state: string; detail: string }[] };
	const cur = prog.steps.find((x) => x.state === 'current');
	// where it stands: each step's line from the API in its tooltip
	if (cur) await expect(ribbon.getByRole('button', { name: /\(current\)/ })).toHaveAttribute('title', cur.detail);
	await expect(ribbon.getByRole('button', { name: /\(done\)/ })).toHaveCount(prog.steps.filter((x) => x.state === 'done').length);
	// every experiment card on the screen belongs to the picked prediction
	const shownSpecs = await page.getByRole('region', { name: /: AutoML experiment$/ }).count();
	expect(shownSpecs).toBeLessThanOrEqual(1);
	// the summary: the recommended model, or the best candidate when none meets every criterion, from the API
	const summary = page.getByRole('region', { name: 'Model test summary' }).first();
	await expect(summary).toBeVisible();
	const exps = (await page.evaluate(async () => (await fetch('/api/predict/experiments')).json())) as { id: number; status: string }[];
	const wapes: string[] = [];
	for (const e of exps.filter((x) => x.status === 'done').slice(0, 8)) {
		const ms = (await page.evaluate(async (id) => (await fetch(`/api/predict/experiments/${id}/models`)).json(), e.id)) as { is_baseline: boolean; metrics: { rolling: { wape: number } } }[];
		for (const m of ms) if (!m.is_baseline) wapes.push(`${(m.metrics.rolling.wape * 100).toFixed(1)}%`);
	}
	const hero = summary.getByRole('article').first();
	await expect(hero).toContainText(/Recommended model|Best candidate/);
	const shown = (await hero.innerText()).match(/(\d+\.\d)%\s*rolling WAPE/)![1];
	expect(wapes).toContain(`${shown}%`);
	await expect(summary.getByRole('img', { name: 'WAPE per backtest origin' })).toBeVisible();
	await expect(summary.getByRole('img', { name: 'Holdout: forecast against what happened' })).toBeVisible({ timeout: 30_000 });
	for (const t of ['Holdout WAPE', 'Bias', '80% interval coverage', 'Data history']) await expect(summary.getByText(t, { exact: true })).toBeVisible();
	const help = page.getByRole('complementary', { name: 'Quick help' });
	await expect(help).toContainText('Who decides');
	await expect(help).toContainText('What happens next');
	await expect(help.getByRole('definition').first()).toBeVisible();
	await ribbon.getByRole('button', { name: /^Approvals/ }).click();
	await expect(page.getByRole('heading', { level: 1, name: 'People decide what goes live.' })).toBeVisible();
	// a threshold's "What is this?" opens its definition in Quick Help without moving the page
	await page.goto('/settings/predictive?tab=overview');
	await expect(page.getByRole('heading', { level: 1, name: 'Set the rules. Then build forecasts.' })).toBeVisible();
	await expect(page.getByRole('navigation', { name: 'Steps to a published forecast' })).toHaveCount(0);
	const before = await page.evaluate(() => window.scrollY);
	await page.getByRole('button', { name: 'What is Maximum absolute bias?' }).click();
	const term = page.locator('#term-max_abs_bias');
	await expect(term).toBeInViewport();
	await expect(term).toContainText('Systematic over- or under-forecasting');
	expect(await page.evaluate(() => window.scrollY)).toBe(before);
	expect(errors, errors.join('\n')).toEqual([]);
});

test('the driver analysis opens on the business drivers: impact this month, correlation %, share and a sentence for every input', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	// the API: a driver model names each business driver with its impact and correlation, the same correlation the
	// driver-against-metric chart uses; a model without drivers says so and points to the driver model
	const exps = (await page.evaluate(async () => (await fetch('/api/predict/experiments')).json())) as { id: number; status: string }[];
	let drvId: number | null = null;
	let lagId: number | null = null;
	let drvSpec = 0;
	for (const e of (exps as { id: number; spec_id: number; status: string }[]).filter((x) => x.status === 'done')) {
		const ms = (await page.evaluate(async (id) => (await fetch(`/api/predict/experiments/${id}/models`)).json(), e.id)) as { id: number; engine: string }[];
		const d = ms.find((m) => m.engine === 'gbm_drivers');
		const l = ms.find((m) => m.engine === 'gbm_lags');
		if (d && l) {
			drvId = d.id;
			lagId = l.id;
			drvSpec = e.spec_id;
			break;
		}
	}
	expect(drvId && lagId).toBeTruthy();
	type BD = { name: string; impact: number; correlation: number | null; share: number; why: string };
	const d = (await page.evaluate(async (id) => (await fetch(`/api/predict/insights/models/${id}/drivers`)).json(), drvId)) as { business_drivers: BD[]; steps: { why: string; impact: number }[] };
	expect(d.business_drivers.length).toBeGreaterThan(0);
	const xy = (await page.evaluate(async (id) => (await fetch(`/api/predict/insights/models/${id}/drivers/xy`)).json(), drvId)) as { drivers: { name: string; correlation: number }[] };
	for (const b of d.business_drivers) {
		expect(b.why).toMatch(/(raises|lowers) the forecast by/);
		const same = xy.drivers.find((x) => x.name === b.name)!;
		expect(b.correlation).toBeCloseTo(same.correlation, 6);
	}
	for (const s of d.steps) expect(s.why).toMatch(/(raises|lowers)/);
	const lag = (await page.evaluate(async (id) => (await fetch(`/api/predict/insights/models/${id}/drivers`)).json(), lagId)) as { business_drivers: BD[]; driver_model: { id: number } | null };
	expect(lag.business_drivers).toEqual([]);
	expect(lag.driver_model?.id).toBe(drvId);
	// the screen opens on the driver model and shows the drivers first
	await page.goto(`/settings/predictive?tab=experiments&p=${drvSpec}`);
	const card = page.getByRole('region', { name: 'Driver analysis', exact: true }).first();
	await expect(card.getByRole('combobox', { name: 'Model for the driver analysis' })).toContainText('(business drivers)');
	const bd = card.getByRole('region', { name: 'Business drivers' });
	await expect(bd).toBeVisible({ timeout: 90_000 });
	await expect(bd).toContainText(/Correlation [+−]\d+%/);
	await expect(bd).toContainText('of what the model leans on');
	await expect(card.getByRole('region', { name: 'Each input in words' }).getByRole('listitem').first()).toBeVisible();
	// a model without drivers says so and switches to the driver model
	const sel = card.getByRole('combobox', { name: 'Model for the driver analysis' });
	const lagOption = sel.locator('option', { hasText: 'Lag-feature' }).first();
	await sel.selectOption(await lagOption.getAttribute('value'));
	await expect(card.getByRole('note')).toContainText('uses no business drivers');
	await card.getByRole('button', { name: /^Show the driver model/ }).click();
	await expect(card.getByRole('region', { name: 'Business drivers' })).toBeVisible({ timeout: 90_000 });
	expect(errors, errors.join('\n')).toEqual([]);
});

test('a forecast is published to a real dashboard row as a job: every step checked, never live on a failure', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	const post = async (url: string, body: unknown) =>
		page.evaluate(
			async ([u, b]) => {
				const r = await fetch(u as string, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) });
				return { status: r.status, body: await r.json() };
			},
			[url, body],
		);
	// the registry: every dashboard of the organisation's catalog has a Forecast row, by module
	const places = (await page.evaluate(async () => (await fetch('/api/predict/placements')).json())) as { id: string; kind: string; dashboard_id?: string }[];
	const cat = (await page.evaluate(async () => (await fetch('/api/packs/dashboards')).json())) as { dashboards: { id: string }[] };
	expect(places.filter((p) => p.kind === 'dashboard_row').map((p) => p.dashboard_id).sort()).toEqual(cat.dashboards.map((d) => d.id).sort());
	const row = 'dashboard:commercial/forecast-row';
	const base = { kind: 'kpi', horizon: 1, audience: 'everyone', reason: 'E2E: a forecast on the commercial dashboard row' };
	// a place the catalog does not hold is refused
	expect((await post('/api/predict/publish-jobs', { ...base, spec_id: 1, title: 'E2E nowhere', placements: ['dashboard:nope/forecast-row'] })).status).toBe(422);
	// a prediction without an authorised version is never live
	const specs = (await page.evaluate(async () => (await fetch('/api/predict/specs')).json())) as { id: number; name: string; deployed_version: number | null }[];
	const undeployed = specs.find((s) => !s.deployed_version)!;
	const bad = await post('/api/predict/publish-jobs', { ...base, spec_id: undeployed.id, title: 'E2E not deployed', placements: [row] });
	expect(bad.body.status).toBe('needs_attention');
	expect(bad.body.steps[0]).toMatchObject({ step: 'deployment', state: 'failed' });
	// a deployed prediction goes live: the steps in order, the place read back with the authorised version's run
	const water = specs.find((s) => s.name === 'Produced water forecast' && s.deployed_version)!;
	const title = 'E2E produced water, commercial row';
	const ok = await post('/api/predict/publish-jobs', { ...base, spec_id: water.id, title, placements: [row] });
	expect(ok.body.status).toBe('live');
	expect(ok.body.steps.map((s: { step: string; state: string }) => `${s.step}:${s.state}`)).toEqual([
		'deployment:done', 'official_run:done', 'warehouse:not_applicable', 'semantic:not_applicable', 'widget:done', 'placement:done',
	]);
	// the same publication again does nothing twice
	expect((await post('/api/predict/publish-jobs', { ...base, spec_id: water.id, title, placements: [row] })).body.id).toBe(ok.body.id);
	// the dashboard shows it on its Forecast row
	await page.goto('/dashboards/commercial');
	const fr = page.getByRole('region', { name: 'Forecast row' });
	await expect(fr).toBeVisible({ timeout: 60_000 });
	await expect(fr).toContainText(title);
	// Publish & place: the row picker by module, the job with its steps
	await page.goto(`/settings/predictive?tab=widgets&p=${water.id}`);
	await expect(page.getByRole('combobox', { name: 'Dashboard row' }).locator('optgroup')).not.toHaveCount(0);
	const jobs = page.getByRole('region', { name: 'Publish jobs' });
	await expect(jobs.getByRole('listitem', { name: `Publish job ${ok.body.id}` })).toContainText('Placement verified');
	// clean up: withdraw the test's widget
	expect((await post(`/api/predict/insights/widgets/${ok.body.widget_id}/unpublish`, { reason: 'E2E: done with the dashboard row test' })).status).toBe(200);
	expect(errors.filter((e) => !/422/.test(e)), errors.join('\n')).toEqual([]);
});

test('external driver discovery: behind the switch, public catalogs filtered here, a proposal is a candidate and never in a model', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	const call = async (method: string, url: string, body?: unknown) =>
		page.evaluate(
			async ([m, u, b]) => {
				const r = await fetch(u as string, { method: m as string, headers: { 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined });
				return { status: r.status, body: await r.json() };
			},
			[method, url, body],
		);
	const before = (await call('GET', '/api/predict/external/providers')).body.enabled as boolean;
	// switched off: listed, not searchable
	await call('PUT', '/api/predict/external/switch', { enabled: false, reason: 'E2E: start from switched off' });
	expect((await call('GET', '/api/predict/external/search?q=temperature')).status).toBe(409);
	await call('PUT', '/api/predict/external/switch', { enabled: true, reason: 'E2E: switch external discovery on' });
	const prov = (await call('GET', '/api/predict/external/providers')).body as { providers: { id: string; state: string }[] };
	// EIA needs a key that this server does not have; the Pink Sheet has no API; ECB and NASA are searched live
	expect(Object.fromEntries(prov.providers.map((p) => [p.id, p.state]))).toMatchObject({ worldbank: 'no_api', ecb: 'live', nasa: 'live' });
	expect(['not_configured', 'not_built']).toContain(prov.providers.find((p) => p.id === 'eia')!.state);
	// a candidate can only come from an allowlisted provider
	const site = await specId(page, 'Site power forecast with drivers');
	expect((await call('POST', '/api/predict/external/candidates', { spec_id: site, provider: 'example.com', series_id: 'x', name: 'x', reason: 'E2E: not an allowlisted provider' })).status).toBe(422);
	// the screen: search, the providers' states, a result with its licence and official link
	await page.goto(`/settings/predictive?tab=experiments&p=${site}`);
	await page.getByRole('region', { name: 'Driver analysis', exact: true }).first().getByRole('tab', { name: '04 External datasets' }).click();
	const panel = page.getByRole('region', { name: 'External driver discovery' });
	await expect(panel.getByRole('list', { name: 'Providers' })).toContainText('Not configured');
	await panel.getByRole('textbox', { name: 'Search public sources' }).fill('wind speed');
	await panel.getByRole('button', { name: 'Search', exact: true }).click();
	const results = panel.getByRole('list', { name: 'Search results' });
	await expect(results.getByRole('listitem').first()).toBeVisible({ timeout: 30_000 });
	await expect(results.getByRole('listitem').first()).toContainText('Licence');
	await expect(results.getByRole('link', { name: 'Official source ↗' }).first()).toHaveAttribute('target', '_blank');
	// propose one not yet proposed: it becomes a candidate with its flow, and is in no model
	const free = results.getByRole('button', { name: 'Propose as candidate' }).first();
	if (await free.count()) {
		await free.click();
		const dlg = page.getByRole('dialog', { name: /^Propose / });
		await dlg.getByRole('textbox', { name: 'Reason' }).fill('E2E: wind may explain the site power load');
		await dlg.getByRole('button', { name: 'Propose' }).click();
		await expect(page.getByRole('status').filter({ hasText: 'Proposed as a candidate driver.' })).toBeVisible();
	}
	const cands = (await call('GET', `/api/predict/external/candidates?spec_id=${site}`)).body as { in_model: boolean; flow: { step: string; state: string }[] }[];
	expect(cands.length).toBeGreaterThan(0);
	for (const c of cands) {
		expect(c.in_model).toBe(false);
		expect(c.flow.find((s) => s.step === 'mapping')!.state).toBe('not_built');
	}
	await expect(panel.getByRole('region', { name: 'Candidate external drivers' }).getByText('Not in any model').first()).toBeVisible();
	// back to how the organisation had it
	await call('PUT', '/api/predict/external/switch', { enabled: before, reason: 'E2E: restore the switch as it was' });
	expect(errors.filter((e) => !/409|422/.test(e)), errors.join('\n')).toEqual([]);
});

test('AutoML: its real state, the pre-test switch, why an experiment did or did not run it, and no invented contributions', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	const call = async (method: string, url: string, body?: unknown) =>
		page.evaluate(
			async ([m, u, b]) => {
				const r = await fetch(u as string, { method: m as string, headers: { 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined });
				return { status: r.status, body: await r.json() };
			},
			[method, url, body],
		);
	const before = (await call('GET', '/api/predict/automl')).body as { state: string; pretest_switch: boolean };
	expect(['not_configured', 'unreachable', 'off', 'ready']).toContain(before.state);
	// only an administrator's switch with a reason changes it; a short reason is refused
	expect((await call('PUT', '/api/predict/automl/switch', { enabled: true, reason: 'short' })).status).toBe(422);
	const on = (await call('PUT', '/api/predict/automl/switch', { enabled: true, reason: 'E2E: add AutoML to the pre-test' })).body;
	expect(on.pretest_switch).toBe(true);
	// the scan shows the state and the worker's version and models (when it answers)
	await page.goto('/settings/predictive?tab=discover');
	const card = page.getByRole('region', { name: 'AutoML pre-test' });
	await expect(card).toBeVisible();
	await expect(card.getByRole('list', { name: 'AutoML state' })).toContainText(on.state === 'ready' ? 'On' : /Not configured|not reachable/);
	// when the worker answers, the administrator sees the switch on the card and it works
	if (on.state === 'ready') {
		await card.getByRole('button', { name: 'Switch off' }).click();
		const dlg = page.getByRole('dialog', { name: 'Take AutoML out of the pre-test' });
		await dlg.getByRole('textbox', { name: 'Reason' }).fill('E2E: the switch on the card');
		await dlg.getByRole('button', { name: 'Switch off' }).click();
		await expect(card.getByRole('button', { name: 'Switch on' })).toBeVisible();
	}
	// an experiment says whether AutoGluon ran and, if not, why
	const fleet = await specId(page, 'Fleet diesel forecast');
	await page.goto(`/settings/predictive?tab=experiments&p=${fleet}`);
	await expect(page.getByRole('note', { name: 'AutoML in this experiment' }).first()).toContainText('AutoGluon');
	// an AutoGluon version's driver analysis shows no invented contributions
	const exps = (await call('GET', '/api/predict/experiments')).body as { id: number; status: string }[];
	for (const e of exps.filter((x) => x.status === 'done')) {
		const ms = (await call('GET', `/api/predict/experiments/${e.id}/models`)).body as { id: number; engine: string }[];
		const ag = ms.find((m) => m.engine === 'autogluon');
		if (!ag) continue;
		const d = (await call('GET', `/api/predict/insights/models/${ag.id}/drivers`)).body as { method: string; steps: unknown[] };
		expect(d.method).toBe('Not available for this model');
		expect(d.steps).toEqual([]);
		break;
	}
	await call('PUT', '/api/predict/automl/switch', { enabled: before.pretest_switch, reason: 'E2E: restore the AutoML switch' });
	expect(errors.filter((e) => !/422/.test(e)), errors.join('\n')).toEqual([]);
});

test('the studio screens follow the reference: scan counts, business setup by name, one approval queue, one picker', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	// Ontology scan: the scan is the header action; the four counts are the open candidates by readiness
	const cands = (await page.evaluate(async () => (await fetch('/api/predict/candidates')).json())) as { status: string; feasibility_status: string }[];
	const open = cands.filter((c) => c.status === 'candidate');
	await page.goto('/settings/predictive?tab=discover');
	await expect(page.getByRole('button', { name: /Scan ontology/ })).toBeVisible();
	await expect(page.getByRole('combobox', { name: 'Prediction the steps follow' })).toHaveCount(0);
	const counts = page.getByRole('region', { name: 'Opportunities by readiness' });
	await expect(counts).toContainText(`Open opportunities${String(open.length).padStart(2, '0')}`);
	// a forecast card draws its measured history as a small line
	await expect(page.getByRole('img', { name: /^Monthly history from / }).first()).toBeVisible({ timeout: 30_000 });
	await expect(counts).toContainText(`Ready to configure${String(open.filter((c) => c.feasibility_status === 'feasible').length).padStart(2, '0')}`);
	await expect(page.getByRole('heading', { name: 'Choose what to predict.' })).toBeVisible();
	await expect(page.getByRole('region', { name: 'Wizards in progress' })).toHaveCount(0);
	// Configure: the business setup with the owner by name, never an e-mail address
	const site = await specId(page, 'Site power forecast with drivers');
	await page.goto(`/settings/predictive?tab=configure&p=${site}`);
	const setup = page.getByRole('region', { name: 'Business setup' }).first();
	await expect(setup).toContainText('01 — Business setup');
	expect(await setup.textContent()).not.toContain('@');
	await expect(page.getByRole('region', { name: 'Forecast quality policy' })).toContainText('Baseline improvement');
	await expect(page.getByRole('region', { name: 'Forecast profile' })).toContainText('months of history');
	// Approvals: one queue for the prediction with its progress and who decides
	await page.goto(`/settings/predictive?tab=approvals&p=${site}`);
	const queue = page.getByRole('region', { name: 'Approval queue' });
	await expect(queue).toContainText('Who needs to decide?');
	await expect(queue).toContainText(/\d+\/\d+/);
	expect(await queue.textContent()).not.toContain('@');
	// Publish & place: the prediction comes from the header, no second picker
	await page.goto(`/settings/predictive?tab=widgets&p=${site}`);
	await expect(page.getByRole('combobox', { name: 'Prediction the steps follow' })).toHaveCount(1);
	const composer = page.getByRole('region', { name: 'Publish a forecast widget' });
	await expect(composer).toBeVisible();
	await expect(composer).toContainText('Site power forecast with drivers');
	await expect(composer.getByRole('combobox', { name: /^Prediction/ })).toHaveCount(0);
	// in the reference order: where first, then the style, then what is ready (UX review, 19 Nov 2026)
	await expect(composer.locator('h3')).toHaveText([/Where should the forecast appear\?/, /Widget style/, /Ready to ship/]);
	await expect(composer.getByRole('radiogroup', { name: 'Widget' }).getByRole('radio')).toHaveCount(4);
	await composer.getByRole('button', { name: /^More styles/ }).click();
	await expect(composer.getByRole('radiogroup', { name: 'Widget' }).getByRole('radio')).toHaveCount(8);
	await expect(composer.getByRole('list', { name: 'Ready to ship' })).toContainText('A place to show it');
	// Live & monitor: a health hero, one register row per forecast in production, actions only for what is not OK
	await page.goto('/settings/predictive?tab=monitoring');
	await expect(page.getByRole('region', { name: 'Model health' })).toContainText('Healthy forecasts');
	const register = page.getByRole('region', { name: 'Production register' });
	await expect(register.getByRole('columnheader')).toHaveText(['Forecast', 'Owner', 'Version', 'Latest run', 'Health', 'Shown on']);
	await expect(register.getByRole('row')).not.toHaveCount(1);
	expect(await register.textContent()).not.toContain('@');
	// Quick Help closes on a desktop, stays closed on the next visit, and reopens with ?
	await page.getByRole('button', { name: 'Close quick help' }).click();
	await expect(page.getByRole('complementary', { name: 'Quick help' })).toBeHidden();
	await page.reload();
	await page.getByRole('button', { name: 'Open quick help' }).click();
	await expect(page.getByRole('complementary', { name: 'Quick help' })).toBeVisible();
	expect(errors, errors.join('\n')).toEqual([]);
});
