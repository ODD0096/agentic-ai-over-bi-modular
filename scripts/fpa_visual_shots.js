// Visual QA of the Budgeting & FP&A screens: signs in through the app's quick sign-in (the account key only; the
// password stays on the server), opens every screen and the main pop-ups, and per viewport records a screenshot, the
// horizontal overflow (scrollWidth > innerWidth), console errors and page errors. Writes a JSON report.
// Usage: node fpa_shots.js <outdir>
const path = require('path');
const fs = require('fs');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const BASE = 'http://localhost:3000';
const OUT = process.argv[2];
fs.mkdirSync(OUT, { recursive: true });
const VIEWPORTS = { d1440: { width: 1440, height: 900 }, t1024: { width: 1024, height: 768 }, m390: { width: 390, height: 844 } };
const report = [];

async function signIn(ctx, key) {
	const r = await ctx.request.post(`${BASE}/api/dev-login`, { data: { key } });
	if (r.status() !== 200) throw new Error(`sign-in ${key}: ${r.status()}`);
}

async function settle(page) {
	await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {});
	await page.waitForTimeout(600);
	// wait while a loading label is on screen
	for (let i = 0; i < 40; i++) {
		const busy = await page.locator('text=/^(Loading…|Calculating…|Checking…)$/').count();
		if (!busy) break;
		await page.waitForTimeout(500);
	}
}

async function shot(page, vp, name, errors) {
	await settle(page);
	const overflow = await page.evaluate(() => {
		const d = document.documentElement;
		return { scrollWidth: d.scrollWidth, innerWidth: window.innerWidth };
	});
	const file = path.join(OUT, `${name}.${vp}.png`);
	await page.screenshot({ path: file, fullPage: true });
	const row = {
		screen: name,
		viewport: vp,
		url: page.url().replace(BASE, ''),
		file: path.basename(file),
		horizontal_overflow: overflow.scrollWidth > overflow.innerWidth + 1,
		scrollWidth: overflow.scrollWidth,
		innerWidth: overflow.innerWidth,
		console_errors: [...errors],
	};
	errors.length = 0;
	report.push(row);
	console.log(JSON.stringify(row));
}

async function run(key, vp, steps) {
	const browser = await chromium.launch();
	const ctx = await browser.newContext({ viewport: VIEWPORTS[vp] });
	await signIn(ctx, key);
	const page = await ctx.newPage();
	const errors = [];
	page.on('console', (m) => m.type() === 'error' && errors.push(m.text().slice(0, 300)));
	page.on('pageerror', (e) => errors.push(`pageerror: ${String(e).slice(0, 300)}`));
	for (const [name, fn] of steps) {
		try {
			await fn(page);
			await shot(page, vp, name, errors);
		} catch (e) {
			report.push({ screen: name, viewport: vp, failed: String(e).slice(0, 400) });
			console.log(`FAILED ${name} ${vp}: ${String(e).slice(0, 200)}`);
		}
	}
	await browser.close();
}

const go = (url) => async (page) => {
	await page.goto(`${BASE}${url}`, { waitUntil: 'domcontentloaded', timeout: 60000 });
};
const click = (url, label, opts = {}) => async (page) => {
	await page.goto(`${BASE}${url}`, { waitUntil: 'domcontentloaded', timeout: 60000 });
	await settle(page);
	await page.getByRole(opts.role || 'button', { name: label, exact: !!opts.exact }).first().click({ timeout: 20000 });
	if (opts.then) await opts.then(page);
};

(async () => {
	let wsProject = null;
	{
		const b = await chromium.launch();
		const c = await b.newContext();
		await signIn(c, 'cdl_head');
		const r = await c.request.get(`${BASE}/api/fpa/workspaces`);
		const ws = await r.json();
		wsProject = (ws.find((w) => w.template_key === 'W01') || ws[0] || {}).project_id;
		await b.close();
	}
	const screens = [
		['home', go('/home')],
		['dashboards-overview', go('/dashboards')],
		['planning-budget', go('/dashboards/planning?tab=budget')],
		['planning-forecast', go('/dashboards/planning?tab=forecast')],
		['planning-scenarios', go('/dashboards/planning?tab=scenarios')],
		['planning-workforce', go('/dashboards/planning?tab=workforce')],
		['planning-drivers', go('/dashboards/planning?tab=drivers')],
		['budget-control', go('/dashboards/budget-control')],
		['actuals-variance', go('/dashboards/actuals-variance')],
		['peer-benchmarking', go('/dashboards/peer-benchmarking')],
		['projects', go('/projects')],
		['workspace-w01', go(`/projects/${wsProject}`)],
	];
	const modals = [
		['modal-reconciliation', click('/dashboards/planning?tab=budget', 'Reconciliation')],
		['modal-budget-transfer', click('/dashboards/budget-control', 'Budget transfer')],
		['modal-sensitivity', click('/dashboards/planning?tab=scenarios', 'Open sensitivity')],
		['modal-monte-carlo', click('/dashboards/planning?tab=scenarios', 'Monte Carlo')],
		['modal-analyse-variance', click('/dashboards/actuals-variance', 'Analyse', { exact: true })],
		['modal-gate-review', click(`/projects/${wsProject}`, 'Open review')],
		['wizard-step1', click('/projects', '+ New project', { exact: false })],
	];
	for (const vp of ['d1440', 't1024', 'm390']) await run('cdl_head', vp, screens);
	for (const vp of ['d1440', 'm390']) await run('cdl_head', vp, modals);
	await run('cdl_admin', 'd1440', [['admin-fpa-settings', go('/admin/fpa')]]);
	await run('cdl_admin', 'm390', [['admin-fpa-settings', go('/admin/fpa')]]);
	await run('qrn_head', 'd1440', [
		['qarnet-dashboards-overview', go('/dashboards')],
		['qarnet-planning-forecast', go('/dashboards/planning?tab=forecast')],
		['qarnet-projects', go('/projects')],
	]);
	await run('cdl_owner', 'd1440', [['owner-dashboards-overview', go('/dashboards')]]).catch(() => {});
	fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 1));
	const bad = report.filter((r) => r.failed || r.horizontal_overflow || (r.console_errors || []).length);
	console.log(`\n${report.length} captures, ${bad.length} with a failure, overflow or console error`);
})();
