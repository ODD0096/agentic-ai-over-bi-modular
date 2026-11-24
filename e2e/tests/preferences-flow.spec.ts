import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* Frontend refactor guard (docs/frontend-refactor/phase-03-state.md): the theme, scale, text size and language live in one store
   (core/store). The profile menu must still change what is on screen at once, keep the choice in the cookie the server reads, and
   come back the same after a reload. The test puts every choice back as it found it. */

test.setTimeout(60_000);

const KNOWN = ['500 GET /api/me/profile'];

const cookie = async (page: Page, name: string) =>
	(await page.context().cookies()).find((c) => c.name === name)?.value;

const openMenu = async (page: Page) => {
	await page.getByRole('button', { name: 'User menu' }).click();
	await expect(page.getByRole('menu', { name: 'Your account' })).toBeVisible();
};

test('theme, scale and text size apply at once, are kept in the cookie, and survive a reload', async ({ page, context }) => {
	const errors = watchErrors(page);
	await page.goto('/home');
	const html = page.locator('html');
	const startTheme = (await html.getAttribute('data-theme')) ?? 'dark';
	const startZoom = (await html.getAttribute('data-zoom')) ?? '90';
	const startText = (await html.getAttribute('data-text')) ?? 'm';

	try {
		const otherTheme = startTheme === 'dark' ? 'Light' : 'Dark';
		await openMenu(page);
		await page.getByRole('radiogroup', { name: 'Theme' }).getByRole('radio', { name: otherTheme }).click();
		await expect(html).toHaveAttribute('data-theme', otherTheme.toLowerCase());
		expect(await cookie(page, 'ff_theme')).toBe(otherTheme.toLowerCase());

		await page.getByRole('radiogroup', { name: 'Scale' }).getByRole('radio', { name: '80%' }).click();
		await expect(html).toHaveAttribute('data-zoom', '80');
		await page.getByRole('radiogroup', { name: 'Text size' }).getByRole('radio', { name: 'Large' }).click();
		await expect(html).toHaveAttribute('data-text', 'l');
		expect(await cookie(page, 'ff_zoom')).toBe('80');
		expect(await cookie(page, 'ff_text')).toBe('l');

		// the server renders the same choice on the next load
		await page.reload();
		await expect(html).toHaveAttribute('data-theme', otherTheme.toLowerCase());
		await expect(html).toHaveAttribute('data-zoom', '80');
		await expect(html).toHaveAttribute('data-text', 'l');

		// and the menu itself reads it back from the store
		await openMenu(page);
		await expect(page.getByRole('radiogroup', { name: 'Theme' }).getByRole('radio', { name: otherTheme })).toHaveAttribute('aria-checked', 'true');
		await expect(page.getByRole('radiogroup', { name: 'Scale' }).getByRole('radio', { name: '80%' })).toHaveAttribute('aria-checked', 'true');
	} finally {
		await context.addCookies([
			{ name: 'ff_theme', value: startTheme, url: page.url() },
			{ name: 'ff_zoom', value: startZoom, url: page.url() },
			{ name: 'ff_text', value: startText, url: page.url() },
		]);
	}
	expect(errors.filter((e) => !KNOWN.some((k) => e.startsWith(k)))).toEqual([]);
});

test('the language switch sets its cookie and the server renders the page right to left', async ({ page, context }) => {
	await page.goto('/home');
	try {
		await openMenu(page);
		// the entry is named in Arabic while the app is in English; choosing it reloads the page
		await Promise.all([
			page.waitForEvent('load'),
			page.getByRole('menuitem', { name: 'العربية' }).click(),
		]);
		expect(await cookie(page, 'ecl_lang')).toBe('ar');
		await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
	} finally {
		await context.addCookies([{ name: 'ecl_lang', value: 'en', url: page.url() }]);
	}
});
