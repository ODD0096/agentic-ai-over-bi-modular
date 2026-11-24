// The FP&A cockpit (owner decision, 17 Nov 2026): All dashboards, the 7 dashboards and their pop-ups, at 1440×900 and
// 375 px, as cvn_cfo. Usage: node e2e/shoot-corvane-cockpit.mjs docs/ui/screens/corvane-cockpit
import { chromium } from 'playwright';
const out = process.argv[2];
const only = process.argv[3];
const base = 'http://localhost:3000';
const b = await chromium.launch();
const pops = {
	'fpa-performance': [['02-ebitda-by-month', [{ label: 'Open EBITDA by month' }]]],
	'fpa-forecast': [
		['04-le-fy', [{ label: 'Open Forecast vs budget · EBITDA FY' }]],
		['06-forecasts-by-metric', [{ label: 'Open Forecasts by metric' }]],
		['08-detail-group-ebitda-drivers', [{ text: 'Group EBITDA' }, { tab: 'Drivers' }]],
		['09-detail-mc-ebitda-metrics', [{ text: 'Midstream & Corporate EBITDA' }]],
	],
	'fpa-budget-control': [
		['11-burn-down', [{ label: 'Open Budget burn-down' }]],
		['13-burn-down-why', [{ label: 'Open Budget burn-down' }, { scroll: true }]],
		['15-burn-down-ds-rtn', [{ label: 'Open Budget burn-down' }, { select: 'DS-RTN' }]],
		['14-budget-fy', [{ kpi: 'Budget FY · USD m' }]],
	],
	'fpa-cycle': [['17-active-cycles', [{ labelStart: 'Open Active cycles' }]]],
	'fpa-executive': [['exec-trend', [{ label: 'Open EBITDA by month' }]]],
	'fpa-data': [['data-mapping', [{ label: 'Open Mapping coverage' }]]],
};
for (const [vw, w, h] of [['desk', 1440, 900], ['m375', 375, 812]]) {
	const ctx = await b.newContext({ viewport: { width: w, height: h } });
	const p = await ctx.newPage();
	await p.goto(base + '/login');
	await p.request.post(base + '/api/dev-login', { data: { key: 'cvn_cfo' }, headers: { Origin: base } });
	const ids = ['', 'fpa-executive', 'fpa-performance', 'fpa-forecast', 'fpa-scenarios', 'fpa-budget-control', 'fpa-cycle', 'fpa-data'];
	for (const id of ids) {
		if (only && id !== only) continue;
		await p.goto(base + '/dashboards' + (id ? '/' + id : ''));
		await p.waitForTimeout(id ? 7000 : 20000);
		await p.screenshot({ path: `${out}/${vw}-${id || 'all'}.png`, fullPage: true });
		const errs = await p.locator('text=/could not be read|not on the dashboard/').allInnerTexts();
		const sx = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
		console.log(vw, id || 'all', 'errors', errs.length, errs.slice(0, 2).join(' | ').slice(0, 200), sx ? 'HSCROLL' : '');
		for (const [name, steps] of pops[id] ?? []) {
			try {
				for (const st of steps) {
					if (st.label) await p.getByRole('button', { name: st.label, exact: true }).first().click();
					if (st.labelStart) await p.locator(`button[aria-label^="${st.labelStart}"]`).first().click();
					if (st.text) await p.getByRole('button', { name: new RegExp('^' + st.text.replace(/[&]/g, '.')) }).first().click();
					if (st.kpi) await p.locator('button', { hasText: st.kpi }).first().click();
					if (st.tab) await p.getByRole('tab', { name: st.tab }).click();
					if (st.select) await p.getByRole('dialog').getByLabel('Budget code').selectOption(st.select);
					if (st.scroll) await p.getByRole('dialog').evaluate((el) => el.scrollTo(0, 99999));
					await p.waitForTimeout(1200);
				}
				await p.waitForTimeout(1500);
				await p.screenshot({ path: `${out}/${vw}-${id}-pop-${name}.png` });
				const msx = await p.getByRole('dialog').evaluate((el) => el.scrollWidth > el.clientWidth + 1);
				console.log('   pop', name, msx ? 'DIALOG-HSCROLL' : 'ok');
			} catch (e) {
				console.log('   pop', name, 'FAILED', String(e).split('\n')[0]);
			}
			await p.keyboard.press('Escape');
			await p.waitForTimeout(300);
		}
	}
	await ctx.close();
}
await b.close();
