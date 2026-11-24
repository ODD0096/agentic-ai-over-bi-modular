import { test as setup, expect } from '@playwright/test';
import { adminCredentials } from './helpers';

setup('sign in as the test administrator', async ({ page }) => {
	const { email, password } = adminCredentials();
	await page.goto('/login');
	const withPassword = page.getByRole('button', { name: /Sign In with Password/i });
	const emailInput = page.locator('input[type="email"]');
	await withPassword.or(emailInput).first().waitFor({ state: 'visible' });
	if (await withPassword.isVisible()) await withPassword.click();
	await emailInput.fill(email);
	await page.locator('input[type="password"]').fill(password);
	await page.getByRole('button', { name: /^Sign in$/i }).click();
	await page.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout: 30_000 });
	await page.context().addCookies([
		{ name: 'ecl_lang', value: 'en', url: 'http://localhost:3000' },
		{ name: 'ecl_ccy', value: 'USD', url: 'http://localhost:3000' },
	]);
	await expect(page.locator('body')).toBeVisible();
	await page.context().storageState({ path: 'results/.auth.json' });
});
