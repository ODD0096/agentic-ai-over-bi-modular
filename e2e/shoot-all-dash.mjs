import { chromium } from 'playwright';
const out = process.argv[2];
const b = await chromium.launch();
for (const [name, key] of [['azirra','azirra'],['sahra','admin'],['nerava','neg_admin']]) {
  for (const [vw, w, h] of [['desk',1440,900],['m375',375,812]]) {
    const ctx = await b.newContext({ viewport: { width: w, height: h } });
    const p = await ctx.newPage();
    await p.goto('http://localhost:3000/login');
    await p.request.post('http://localhost:3000/api/dev-login', { data: { key }, headers: { Origin: 'http://localhost:3000' } });
    await p.goto('http://localhost:3000/dashboards'); await p.waitForTimeout(5000);
    const hrefs = await p.$$eval('a[href^="/dashboards/"]', as => [...new Set(as.map(a => a.getAttribute('href')))]);
    for (const href of (vw === 'desk' ? hrefs : hrefs.slice(0, 1))) {
      await p.goto('http://localhost:3000' + href); await p.waitForTimeout(8000);
      const slug = href.split('/').pop();
      await p.screenshot({ path: `${out}/${name}-${vw}-${slug}.png`, fullPage: true });
      const sx = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth);
      console.log(name, vw, slug, sx ? 'HSCROLL' : '');
    }
    await ctx.close();
  }
}
await b.close();
