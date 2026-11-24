// Clipping check: on each FP&A screen, elements that extend past the viewport's left/right edge without a
// horizontally scrolling or clipping ancestor (those are cut off for the reader). Prints offenders per screen.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const BASE = 'http://localhost:3000';
const ROUTES = [
	'/home', '/dashboards', '/dashboards/planning?tab=budget', '/dashboards/planning?tab=forecast',
	'/dashboards/planning?tab=scenarios', '/dashboards/planning?tab=workforce', '/dashboards/planning?tab=drivers',
	'/dashboards/budget-control', '/dashboards/actuals-variance', '/dashboards/peer-benchmarking', '/projects',
];
const probe = () => {
	const W = window.innerWidth;
	const scrolls = (el) => {
		for (let p = el.parentElement; p; p = p.parentElement) {
			const o = getComputedStyle(p).overflowX;
			if (o === 'auto' || o === 'scroll' || o === 'hidden' || o === 'clip') {
				if (p === document.documentElement || p === document.body) return false;
				return true;
			}
		}
		return false;
	};
	const out = [];
	for (const el of document.querySelectorAll('body *')) {
		const r = el.getBoundingClientRect();
		if (!r.width || !r.height) continue;
		if ((r.right > W + 1 || r.left < -1) && !scrolls(el)) {
			const st = getComputedStyle(el);
			if (st.position === 'fixed' && (r.left >= W || r.right <= 0)) continue; // off-canvas drawers
			out.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 40)} [${Math.round(r.left)}–${Math.round(r.right)}] ${String(el.textContent || '').trim().slice(0, 40)}`);
		}
	}
	const wide = [];
	for (const el of document.querySelectorAll('body *')) {
		const o = getComputedStyle(el).overflowX;
		if ((o === 'auto' || o === 'scroll') && el.scrollWidth > el.clientWidth + 1) {
			const r = el.getBoundingClientRect();
			wide.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 50)} w=${Math.round(r.width)} sw=${el.scrollWidth} first=${el.firstElementChild ? el.firstElementChild.tagName.toLowerCase() : ''}`);
		}
	}
	return { W, n: out.length, top: out.slice(0, 4), scrollers: wide.slice(0, 8) };
};
(async () => {
	const b = await chromium.launch();
	for (const vp of [{ width: 390, height: 844 }, { width: 1024, height: 768 }]) {
		const ctx = await b.newContext({ viewport: vp });
		await ctx.request.post(`${BASE}/api/dev-login`, { data: { key: 'cdl_head' } });
		const page = await ctx.newPage();
		for (const r of ROUTES) {
			await page.goto(BASE + r, { waitUntil: 'domcontentloaded', timeout: 60000 });
			await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {});
			await page.waitForTimeout(1200);
			const res = await page.evaluate(probe);
			console.log(JSON.stringify({ vp: vp.width, route: r, ...res }));
		}
		await ctx.close();
	}
	await b.close();
})();
