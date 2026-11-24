import { test, expect, type APIRequestContext } from '@playwright/test';
import { watchErrors } from './helpers';

/* Frontend refactor guard (docs/frontend-refactor/phase-02-services-and-queries.md): the tag settings page reads and writes through
   core/services/tags. A create, a duplicate name, a rename and a delete must behave as they did on the old wrapper, and the
   message the backend wrote for the duplicate must reach the person. Uses a unique name and removes it afterwards. */

// this test's own tags (and those left by an earlier run that died half way)
const PREFIXES = ['rf-', 'zz-refactor-'];

const removeTestTags = async (request: APIRequestContext) => {
	for (const prefix of PREFIXES) {
		const res = await request.get(`/api/tags?query=${encodeURIComponent(prefix)}`);
		if (!res.ok()) continue;
		const { data } = (await res.json()) as { data: { id: string; name: string }[] };
		for (const tag of data.filter((t) => t.name.startsWith(prefix))) await request.delete(`/api/tags/${tag.id}`);
	}
};

test.setTimeout(60_000);

test('create, reject a duplicate, rename and delete a tag from the settings page', async ({ page, request }) => {
	const errors = watchErrors(page);
	// tag names are capped at 25 characters
	const name = `rf-${Date.now()}`;
	const renamed = `${name}r`;
	try {
		await page.goto('/settings/tags');
		await page.getByRole('button', { name: /Create New Tag|Create/ }).first().click();
		const dialog = page.getByRole('dialog');
		await dialog.getByPlaceholder('Type Tag Name').fill(name);
		await dialog.getByRole('button', { name: 'Create', exact: true }).click();
		await expect(page.getByText(name, { exact: true })).toBeVisible();

		// the same name again: the backend refuses with its own wording, and the dialog shows it
		await page.getByRole('button', { name: /Create New Tag/ }).first().click();
		await page.getByRole('dialog').getByPlaceholder('Type Tag Name').fill(name);
		await page.getByRole('dialog').getByRole('button', { name: 'Create', exact: true }).click();
		await expect(page.getByRole('dialog').getByText(/already|exists|taken/i)).toBeVisible();
		await page.getByRole('dialog').getByRole('button', { name: /Cancel|Close/ }).first().click();

		// rename
		await page.getByRole('button', { name: `Actions for ${name}` }).click();
		await page.getByRole('button', { name: 'Rename Tag' }).click();
		const renameDialog = page.getByRole('dialog');
		await renameDialog.getByPlaceholder('Type Tag Name').fill(renamed);
		await renameDialog.getByRole('button', { name: 'Save', exact: true }).click();
		await expect(page.getByText(renamed, { exact: true })).toBeVisible();

		// delete
		await page.getByRole('button', { name: `Actions for ${renamed}` }).click();
		await page.getByRole('button', { name: 'Delete Tag' }).click();
		await page.getByRole('dialog').getByRole('button', { name: /^Delete$/ }).click();
		await expect(page.getByText(renamed, { exact: true })).toHaveCount(0);
	} finally {
		await removeTestTags(request);
	}
	// Allowed: the deliberate duplicate (409), and /api/me/profile, which answers 500 for the test administrator on this stack with or
	// without the refactor (that account has no organisation profile).
	const allowed = ['409 POST /api/tags', '500 GET /api/me/profile'];
	expect(errors.filter((e) => !allowed.some((prefix) => e.startsWith(prefix)))).toEqual([]);
});
