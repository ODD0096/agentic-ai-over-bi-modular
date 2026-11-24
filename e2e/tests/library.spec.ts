import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* Admin → AI library: tools take their content and format from approved skills; prompts get an organisation version. */

const as = async (page: Page, key: string) => {
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const s = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(s).toBe(200);
};

test.use({ storageState: { cookies: [], origins: [] } });

test('tools, skills and prompts: a draft skill cannot be used, an approved one shapes the deck; all reverted', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	await page.goto('/admin/tools');
	await expect(page.getByRole('article', { name: 'PowerPoint deck' })).toContainText('makes a file');
	await expect(page.getByRole('navigation', { name: 'Admin sections' }).getByRole('link', { name: 'Skills' })).toBeVisible();

	const api = async (url: string, method: 'POST' | 'PUT', data: unknown) => {
		const r = method === 'POST' ? await page.request.post(url, { data }) : await page.request.put(url, { data });
		return { status: r.status(), body: await r.json() };
	};
	const made = await api('/api/packs/admin/library/skills', 'POST', {
		name: 'E2E slate format',
		kind: 'format',
		tools: ['powerpoint'],
		body: '',
		settings: { accent: '#334155', accent_soft: '#F1F5F9', heading_font: 'Calibri', body_font: 'Calibri', decision_callouts: false },
		reason: 'e2e check of the format slot',
	});
	expect(made.status).toBe(200);
	const sk = made.body.skills.find((s: { name: string; status: string }) => s.name === 'E2E slate format' && s.status === 'draft');
	expect((await api('/api/packs/admin/library/tools/powerpoint', 'PUT', { format_skill: sk.ref, reason: 'a draft is refused' })).status).toBe(422);
	expect((await api(`/api/packs/admin/library/skills/${sk.id}/decision`, 'POST', { decision: 'approve', reason: 'approved in e2e' })).status).toBe(200);
	expect((await api('/api/packs/admin/library/tools/powerpoint', 'PUT', { format_skill: sk.ref, reason: 'use the e2e format' })).status).toBe(200);
	await page.goto('/admin/tools');
	await expect(page.getByRole('article', { name: 'PowerPoint deck' }).getByLabel('Format skill')).toHaveValue(sk.ref);

	// switched off: nobody can run it
	expect((await api('/api/packs/admin/library/tools/powerpoint', 'PUT', { enabled: false, reason: 'e2e switch off' })).status).toBe(200);
	expect((await page.request.get('/api/packs/export/pptx?dashboards=executive')).status()).toBe(403);

	// back to how it was
	await api('/api/packs/admin/library/tools/powerpoint', 'PUT', { enabled: true, format_skill: '', content_skill: '', reason: 'e2e done, defaults again' });
	await api(`/api/packs/admin/library/skills/${sk.id}/decision`, 'POST', { decision: 'retire', reason: 'e2e done, retire the test skill' });

	// a prompt: open, the organisation's version, back to the shipped one
	await page.goto('/admin/prompts?q=dashboard_suggestions');
	await page.getByRole('row', { name: /dashboard suggestions/ }).getByRole('button', { name: 'Open' }).click();
	// the prompt opens in a centred pop-up with its revisions (Admin → Prompts, 13 Nov 2026); its shipped text is shown
	const editor = page.getByRole('dialog', { name: 'platform/dashboard_suggestions' });
	await expect(editor).toContainText('In use for new runs');
	await editor.getByRole('tab', { name: 'Shipped text' }).click();
	await expect(editor).toContainText(/dashboard/i);
	await editor.getByRole('button', { name: 'Close' }).click();
	const key = 'platform/dashboard_suggestions';
	const changed = await api(`/api/packs/admin/library/prompts/${key}`, 'PUT', { text: 'E2E: propose three dashboards for this person, from their function and the tiles they use.', reason: 'e2e prompt check' });
	expect(changed.body.overridden).toBe(true);
	const back = await api(`/api/packs/admin/library/prompts/${key}`, 'PUT', { text: null, reason: 'e2e done, shipped prompt again' });
	expect(back.body.overridden).toBe(false);
	expect(errors, errors.join('\n')).toEqual([]);
});

test('a person without the admin role cannot open the library', async ({ page }) => {
	await as(page, 'azirra_owner');
	expect((await page.request.get('/api/packs/admin/library')).status()).toBe(403);
});

test('designed decks: offered in Export, listed under Reports with the runner state, refused when the tool is off', async ({ page }) => {
	await as(page, 'azirra');
	await page.goto('/dashboards/executive');
	await page.getByRole('button', { name: 'Export' }).click();
	await expect(page.getByRole('menuitem', { name: /All dashboards/ })).toBeVisible();
	await page.keyboard.press('Escape');
	const list = await (await page.request.get('/api/packs/designed-decks')).json();
	expect(Array.isArray(list.decks)).toBe(true);
	expect(list.runner).toHaveProperty('reachable');
	// switched off in Admin → Tools: nobody can ask for one (no run is started by this test)
	expect((await page.request.put('/api/packs/admin/library/tools/designed_deck', { data: { enabled: false, reason: 'e2e switch off' } })).status()).toBe(200);
	expect((await page.request.post('/api/packs/designed-decks', { data: { dashboards: ['executive'] } })).status()).toBe(403);
	expect((await page.request.put('/api/packs/admin/library/tools/designed_deck', { data: { enabled: true, reason: 'e2e done, on again' } })).status()).toBe(200);
});
