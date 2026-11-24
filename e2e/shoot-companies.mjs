import { chromium } from 'playwright';
const out = process.argv[2];
const cos = [['sahra','admin'],['azirra','azirra'],['cedarline','cdl_admin'],['qarnet','qrn_admin'],['nerava','neg_admin']];
const b = await chromium.launch();
for (const [name, key] of cos) {
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const p = await ctx.newPage();
  await p.goto('http://localhost:3000/login');
  const r = await p.request.post('http://localhost:3000/api/dev-login', { data: { key }, headers: { Origin: 'http://localhost:3000' } });
  await p.goto('http://localhost:3000/dashboards'); await p.waitForTimeout(6000);
  await p.screenshot({ path: `${out}/${name}-1-all.png`, fullPage: true });
  const cards = await p.locator('text=/Open dashboard/').allInnerTexts();
  const open = p.locator('text=/Open dashboard/').first();
  if (await open.count()) { await open.click(); await p.waitForTimeout(9000); await p.screenshot({ path: `${out}/${name}-2-dashboard.png`, fullPage: true }); }
  const titles = await p.locator('h1,h2,h3').allInnerTexts();
  console.log(name, r.status(), 'cards', cards.length, '|', p.url(), '|', titles.slice(0, 14).join(' / ').replace(/\n/g,' '));
  await ctx.close();
}
await b.close();
