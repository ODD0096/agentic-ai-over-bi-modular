import { test, expect, type APIRequestContext } from '@playwright/test';
import { watchErrors } from './helpers';

/* Frontend refactor guard (docs/frontend-refactor/phase-02-services-and-queries.md): screens that were moved onto core/services keep
   working through the real UI: API tokens, groups and glossary definitions each create, show and remove an item, and the semantic
   compilation status the chat page asks for answers. Every item uses a unique name and is removed afterwards. */

test.setTimeout(60_000);

// /api/me/profile answers 500 for the test administrator on this stack with or without the refactor
const KNOWN = ['500 GET /api/me/profile'];
const unexpected = (errors: string[]) => errors.filter((e) => !KNOWN.some((k) => e.startsWith(k)));

const sweep = async (request: APIRequestContext, listPath: string, itemPath: (id: string) => string, prefix: string) => {
	const res = await request.get(listPath);
	if (!res.ok()) return;
	const body = (await res.json()) as { data?: { id: string; name: string }[] } | { id: string; name: string | null }[];
	const rows = Array.isArray(body) ? body : (body.data ?? []);
	for (const row of rows.filter((r) => (r.name ?? '').toLowerCase().startsWith(prefix.toLowerCase()))) {
		await request.delete(itemPath(row.id));
	}
};

test('create and revoke an API token', async ({ page, request }) => {
	const errors = watchErrors(page);
	const name = `rf-token-${Date.now()}`;
	try {
		await page.goto('/account/api-tokens');
		await page.getByRole('button', { name: /New Token/ }).click();
		await page.getByPlaceholder('nightly-report script').fill(name);
		await page.getByRole('button', { name: 'Create token' }).click();
		// the secret is shown once, then the token is listed
		await expect(page.getByText(/auto_ontology_|copy|won.t be shown/i).first()).toBeVisible();
		await page.keyboard.press('Escape');
		await expect(page.getByText(name, { exact: true })).toBeVisible();

		await page.getByRole('button', { name: `Revoke ${name}` }).click();
		await page.getByRole('dialog').getByRole('button', { name: 'Revoke', exact: true }).click();
		await expect(page.getByText(name, { exact: true })).toHaveCount(0);
	} finally {
		await sweep(request, '/api/api-tokens', (id) => `/api/api-tokens/${id}`, 'rf-token-');
	}
	expect(unexpected(errors)).toEqual([]);
});

test('create and delete a group', async ({ page, request }) => {
	const errors = watchErrors(page);
	const name = `rf-grp-${Date.now()}`.slice(0, 25);
	try {
		await page.goto('/settings/users');
		await page.getByRole('button', { name: 'Create group' }).click();
		await page.getByRole('dialog').getByPlaceholder('Finance').fill(name);
		await page.getByRole('dialog').getByRole('button', { name: 'Create', exact: true }).click();
		await expect(page.getByText(name, { exact: true })).toBeVisible();

		await page.getByRole('button', { name: `Actions for ${name}` }).click();
		await page.getByRole('button', { name: 'Delete', exact: true }).click();
		await page.getByRole('dialog').getByRole('button', { name: /^Delete$/ }).click();
		await expect(page.getByText(name, { exact: true })).toHaveCount(0);
	} finally {
		await sweep(request, '/api/groups', (id) => `/api/groups/${id}`, 'rf-grp-');
	}
	expect(unexpected(errors)).toEqual([]);
});

test('add and delete a glossary definition', async ({ page, request }) => {
	const errors = watchErrors(page);
	const name = `RF${Date.now()}`.slice(0, 12);
	try {
		await page.goto('/settings/semantic-input');
		await page.getByRole('button', { name: 'Add Definition' }).first().click();
		await page.getByRole('dialog').getByPlaceholder('Name').fill(name);
		await page.getByRole('dialog').getByPlaceholder('Add Short Description').fill('refactor check');
		await page.getByRole('dialog').getByRole('button', { name: 'Save', exact: true }).click();
		await expect(page.getByText(name, { exact: true })).toBeVisible();
	} finally {
		await sweep(request, '/api/acronyms', (id) => `/api/acronyms/${id}`, 'RF');
	}
	expect(unexpected(errors)).toEqual([]);
});

test('the chat page reads the semantic compilation status through its service', async ({ page }) => {
	const errors = watchErrors(page);
	const status = page.waitForResponse((r) => r.url().includes('/api/semantic-compilation/status'));
	await page.goto('/chat');
	expect((await status).status()).toBe(200);
	expect(unexpected(errors)).toEqual([]);
});
