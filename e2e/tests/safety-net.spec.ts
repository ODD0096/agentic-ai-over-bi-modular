import { test, expect, type APIRequestContext, type Browser, type Page } from '@playwright/test';

/* Phase 0 of the roadmap (docs/review/ROADMAP-AND-SPECS.md): the acceptance checks that run in the browser or
   against the running app's own routes. The backend halves are API tests under auto_ontology/. */

const anonymous = (playwright: { request: { newContext: (o: object) => Promise<APIRequestContext> } }, baseURL?: string) =>
	playwright.request.newContext({ baseURL, storageState: { cookies: [], origins: [] } });

test.describe('0.1 the Arabic dictionary', () => {
	test('needs a session', async ({ playwright, baseURL }) => {
		const anon = await anonymous(playwright, baseURL);
		expect((await anon.get('/api/i18n/dict')).status()).toBe(401);
		expect((await anon.post('/api/i18n/translate', { data: { texts: ['Settings'] } })).status()).toBe(401);
		await anon.dispose();
	});

	test('Arabic mode still translates the navigation and buttons', async ({ page }) => {
		await page.context().addCookies([{ name: 'ecl_lang', value: 'ar', url: 'http://localhost:3000' }]);
		try {
			await page.goto('/chat');
			await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
			// the main navigation (its own label is translated too) and a button
			const nav = page.getByRole('navigation', { name: 'الرئيسية' });
			// every item is translated (the names come from the organisation's dictionary, so the exact words may change):
			// at least the eight items of the current navbar, none of them left in Latin letters
			await expect.poll(async () => nav.getByRole('link').count(), { timeout: 30_000 }).toBeGreaterThanOrEqual(8);
			await expect
				.poll(async () => (await nav.getByRole('link').evaluateAll((ls) => ls.map((l) => l.getAttribute('aria-label') ?? l.textContent ?? ''))).filter((n) => /[A-Za-z]{3,}/.test(n)), { timeout: 30_000 })
				.toEqual([]);
			await expect(page.getByRole('button', { name: /محادثة جديدة/ })).toBeVisible();
			// the dictionary the page read is the organisation's own, behind the session
			const dict = await page.request.get('/api/i18n/dict');
			expect(dict.status()).toBe(200);
			expect((await dict.json()).entries['Settings']).toBe('الإعدادات');
		} finally {
			await page.context().addCookies([{ name: 'ecl_lang', value: 'en', url: 'http://localhost:3000' }]);
		}
	});
});

test.describe('0.2 the login destination and security headers', () => {
	const HOSTILE = ['javascript:alert(1)', 'https://example.com', '//example.com', '/\\example.com', '/\t/example.com'];

	for (const next of HOSTILE) {
		test(`a signed-in visit to /login?next=${JSON.stringify(next)} lands on home`, async ({ page }) => {
			await page.goto('/');
			const home = new URL(page.url()).pathname; // where / sends this person
			let dialog = false;
			page.on('dialog', (d) => {
				dialog = true;
				void d.dismiss();
			});
			await page.goto(`/login?next=${encodeURIComponent(next)}`);
			await page.waitForURL((u) => u.pathname !== '/login', { timeout: 30_000 });
			const url = new URL(page.url());
			expect(url.origin).toBe('http://localhost:3000');
			expect(url.pathname).toBe(home);
			expect(dialog).toBe(false);
		});
	}

	test('signing in with a hostile destination lands in the app', async ({ browser }) => {
		const { adminCredentials } = await import('./helpers');
		const { email, password } = adminCredentials();
		const context = await browser.newContext({ storageState: { cookies: [], origins: [] } });
		const page = await context.newPage();
		await page.goto(`/login?next=${encodeURIComponent('https://example.com/phish')}`);
		const withPassword = page.getByRole('button', { name: /Sign In with Password/i });
		if (await withPassword.isVisible().catch(() => false)) await withPassword.click();
		await page.locator('input[type="email"]').fill(email);
		await page.locator('input[type="password"]').fill(password);
		await page.getByRole('button', { name: /^Sign in$/i }).click();
		await page.waitForURL((u) => u.pathname !== '/login', { timeout: 30_000 });
		expect(new URL(page.url()).origin).toBe('http://localhost:3000');
		await context.close();
	});

	test('pages carry the security headers and a nonce policy', async ({ page }) => {
		const res = (await page.goto('/chat'))!;
		const h = res.headers();
		expect(h['content-security-policy']).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic'/);
		expect(h['content-security-policy']).toContain("frame-ancestors 'none'");
		expect(h['content-security-policy']).toContain("object-src 'none'");
		expect(h['x-frame-options']).toBe('DENY');
		expect(h['x-content-type-options']).toBe('nosniff');
		expect(h['referrer-policy']).toBe('same-origin');
		expect(h['strict-transport-security'], 'no HSTS on localhost').toBeUndefined();
		// the nonce is fresh per request and on Next's own scripts
		const again = (await page.request.get('/chat')).headers()['content-security-policy'];
		expect(again).not.toBe(h['content-security-policy']);
		const nonce = h['content-security-policy'].match(/'nonce-([^']+)'/)![1];
		expect(await page.locator('script[src]').first().evaluate((s) => (s as HTMLScriptElement).nonce)).toBe(nonce);
	});

	test("the widget frame's host page keeps its own policy and may be framed by the app only", async ({ request }) => {
		const res = await request.get('/oiu-frame');
		expect(res.status()).toBe(200);
		const csp = res.headers()['content-security-policy'];
		expect(csp).toContain("script-src 'unsafe-inline' https://cdn.jsdelivr.net");
		expect(csp).toContain("frame-ancestors 'self'");
		expect(csp).not.toContain('nonce-');
		expect(res.headers()['x-frame-options']).toBeUndefined();
	});

	const ROUTES = ['/chat', '/admin', '/admin/people', '/dashboards', '/forecasts', '/data', '/reports', '/spaces', '/tasks',
		'/automations', '/personalize', '/plugins', '/tests', '/analytics', '/exploration', '/terms', '/settings/users',
		'/settings/connections', '/models', '/account/api-tokens'];

	test('no page raises a content security policy violation', async ({ page }) => {
		const violations: string[] = [];
		await page.addInitScript(() => {
			document.addEventListener('securitypolicyviolation', (e) => {
				(window as unknown as { __csp: string[] }).__csp ??= [];
				(window as unknown as { __csp: string[] }).__csp.push(`${e.violatedDirective} ${e.blockedURI}`);
			});
		});
		page.on('console', (m) => {
			if (/Content Security Policy|Refused to (load|execute|connect|frame)/i.test(m.text())) violations.push(`${page.url()}: ${m.text()}`);
		});
		for (const route of ROUTES) {
			await page.goto(route);
			await page.waitForLoadState('networkidle').catch(() => {});
			const seen = await page.evaluate(() => (window as unknown as { __csp?: string[] }).__csp ?? []);
			violations.push(...seen.map((v) => `${route}: ${v}`));
		}
		expect(violations).toEqual([]);
	});
});

test.describe('0.3 the organisation boundary in the frontend layer', () => {
	// the Azirra administrator is an organisation administrator only; the test administrator (the bank's) is also
	// the platform administrator (PLATFORM_ADMIN_USER_IDS)
	const signIn = async (browser: Browser, prefix: string) => {
		const { envCredentials } = await import('./helpers');
		const { email, password } = envCredentials(prefix);
		test.skip(!email || !password, `${prefix}_EMAIL / _PASSWORD not in .env`);
		const context = await browser.newContext({ storageState: { cookies: [], origins: [] } });
		const page = await context.newPage();
		await page.goto('/login');
		const withPassword = page.getByRole('button', { name: /Sign In with Password/i });
		if (await withPassword.isVisible().catch(() => false)) await withPassword.click();
		await page.locator('input[type="email"]').fill(email);
		await page.locator('input[type="password"]').fill(password);
		await page.getByRole('button', { name: /^Sign in$/i }).click();
		await page.waitForURL((u) => u.pathname !== '/login', { timeout: 30_000 });
		return { context, page };
	};

	test('the Azirra administrator sees no bank account and cannot manage one; the platform administrator can', async ({ browser, page }) => {
		// the platform administrator (the default signed-in context) lists every account
		const all = await page.request.get('/api/auth/admin/list-users?limit=200');
		expect(all.status()).toBe(200);
		const users = (await all.json()).users as { id: string; email: string }[];
		const bank = users.filter((u) => /sahragulfbank|rania\.aziz|faisal\.alrashid/.test(u.email));
		expect(bank.length).toBeGreaterThan(0);
		const bankViewer = bank.find((u) => !u.email.startsWith('admin@'))!;

		const { context, page: azirra } = await signIn(browser, 'AZIRRA_DEMO_ADMIN');
		try {
			// the Users page sends an organisation administrator to their own people, with no bank account on it
			await azirra.goto('/settings/users');
			await expect(azirra).toHaveURL(/\/admin\/people/);
			await azirra.waitForLoadState('networkidle').catch(() => {});
			const text = await azirra.locator('body').innerText();
			for (const u of bank) expect(text).not.toContain(u.email);
			// the auth library's admin endpoints and the invitation routes refuse them
			expect((await azirra.request.get('/api/auth/admin/list-users')).status()).toBe(403);
			const setPw = await azirra.request.post('/api/auth/admin/set-user-password', {
				data: { userId: bankViewer.id, newPassword: 'not-applied-123456' },
			});
			expect(setPw.status()).toBe(403);
			expect((await azirra.request.post('/api/invitations/reset', { data: { userId: bankViewer.id } })).status()).toBe(403);
			expect((await azirra.request.get('/api/invitations')).status()).toBe(403);
			// the analytics route returns only Azirra's own questions
			const mine = await azirra.request.get('/api/analytics?limit=500');
			expect(mine.status()).toBe(200);
			const rows = (await mine.json()).data as { user: { id: string } }[];
			const bankIds = new Set(bank.map((u) => u.id));
			expect(rows.filter((r) => bankIds.has(r.user.id))).toEqual([]);
		} finally {
			await context.close();
		}

		// the platform administrator still can: a reset invitation for the bank viewer (removed again)
		const reset = await page.request.post('/api/invitations/reset', { data: { userId: bankViewer.id } });
		expect(reset.status()).toBe(201);
		const invitations = (await (await page.request.get('/api/invitations')).json()).invitations as { id: string; email: string }[];
		const made = invitations.find((i) => i.email === bankViewer.email);
		if (made) expect((await page.request.delete(`/api/invitations/${made.id}`)).status()).toBe(200);
	});

	test("another person's answer page is not found", async ({ browser, page }) => {
		const messageId = `e2e-p0-${Date.now()}`;
		const res = await page.request.post('/api/openui/stream', {
			data: {
				kind: 'answer',
				request: 'Show these values by region',
				message_id: messageId,
				rows: [
					{ region: 'North', value: 12 },
					{ region: 'South', value: 7 },
				],
			},
			timeout: 170_000,
		});
		expect(res.status()).toBe(200);
		expect(await res.text()).toMatch(/"t":\s*"done"/);
		const own = await page.request.get(`/api/openui/answer/${messageId}`);
		expect(own.status()).toBe(200);
		expect((await own.json()).source).toBeTruthy();

		const { context, page: azirra } = await signIn(browser, 'AZIRRA_DEMO_ADMIN');
		try {
			expect((await azirra.request.get(`/api/openui/answer/${messageId}`)).status()).toBe(404);
		} finally {
			await context.close();
		}
	});
});

test.describe('0.4 every backend route knows its caller and organisation', () => {
	const signIn = async (browser: Browser, prefix: string) => {
		const { envCredentials } = await import('./helpers');
		const { email, password } = envCredentials(prefix);
		test.skip(!email || !password, `${prefix}_EMAIL / _PASSWORD not in .env`);
		const context = await browser.newContext({ storageState: { cookies: [], origins: [] } });
		const page = await context.newPage();
		await page.goto('/login');
		const withPassword = page.getByRole('button', { name: /Sign In with Password/i });
		if (await withPassword.isVisible().catch(() => false)) await withPassword.click();
		await page.locator('input[type="email"]').fill(email);
		await page.locator('input[type="password"]').fill(password);
		await page.getByRole('button', { name: /^Sign in$/i }).click();
		await page.waitForURL((u) => u.pathname !== '/login', { timeout: 30_000 });
		return { context, page };
	};

	test("each organisation's catalogue pages show nothing of the other's databases", async ({ browser, page }) => {
		const dbs = async (p: Page) =>
			((await (await p.request.get('/api/datasources/dbs')).json()).data as { id: string; name: string }[]);
		const bank = await dbs(page);
		const { context, page: azirra } = await signIn(browser, 'AZIRRA_DEMO_ADMIN');
		try {
			const energy = await dbs(azirra);
			expect(bank.length).toBeGreaterThan(0);
			expect(energy.length).toBeGreaterThan(0);
			for (const [who, mine, theirs] of [
				[page, bank, energy],
				[azirra, energy, bank],
			] as const) {
				const theirNames = theirs.map((d) => d.name);
				const theirIds = theirs.map((d) => d.id);
				const conns = (await (await who.request.get('/api/connections')).json()).data as { database_name: string }[];
				for (const c of conns) expect(theirNames).not.toContain(c.database_name);
				const graph = JSON.stringify(await (await who.request.get('/api/exploration/graph')).json());
				for (const id of theirIds) expect(graph).not.toContain(id);
				const terms = JSON.stringify(await (await who.request.get('/api/terms?limit=100')).json());
				for (const n of theirNames) expect(terms).not.toContain(n);
				const search = await who.request.post('/api/search/global-search', { data: { search_term: theirNames[0].slice(0, 6) } });
				const hits = JSON.stringify((await search.json()).data ?? []);
				for (const n of theirNames) expect(hits).not.toContain(`"${n}"`);
				// naming the other organisation's database is not found
				expect((await who.request.get(`/api/schemas/${theirIds[0]}`)).status()).toBe(404);
				expect((await who.request.get(`/api/exploration/graph?database_id=${theirIds[0]}`)).status()).toBe(404);
				expect(mine.length).toBeGreaterThan(0);
			}
			// what acts on every organisation is for platform administrators: the Azirra administrator is not one
			expect((await azirra.request.post('/api/semantic-compilation/reset')).status()).toBe(403);
			expect((await azirra.request.delete(`/api/connections/${energy[0].name}`)).status()).toBe(403);
		} finally {
			await context.close();
		}
	});
});
