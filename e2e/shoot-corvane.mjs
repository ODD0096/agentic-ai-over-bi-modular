import { chromium } from 'playwright';
const out = process.argv[2];
const b = await chromium.launch();
for (const [vw, w, h] of [['desk',1440,900],['m375',375,812]]) {
  const ctx = await b.newContext({ viewport: { width: w, height: h } });
  const p = await ctx.newPage();
  await p.goto('http://localhost:3000/login');
  const r = await p.request.post('http://localhost:3000/api/dev-login', { data: { key: 'cvn_cfo' }, headers: { Origin: 'http://localhost:3000' } });
  const ids = ['', 'fpa-executive','fpa-performance','fpa-forecast','fpa-scenarios','fpa-budget-control','fpa-cycle','fpa-data'];
  for (const id of (vw === 'desk' ? ids : ids.slice(0, 2))) {
    await p.goto('http://localhost:3000/dashboards' + (id ? '/' + id : '')); await p.waitForTimeout(9000);
    await p.screenshot({ path: `${out}/${vw}-${id || 'all'}.png`, fullPage: true });
    const errs = await p.locator('text=/could not be read|No rows/').allInnerTexts();
    const sx = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth);
    console.log(vw, id || 'all', r.status(), 'errors', errs.length, errs.slice(0,2).join(' | ').slice(0,200), sx ? 'HSCROLL' : '');
  }
  await ctx.close();
}
await b.close();
