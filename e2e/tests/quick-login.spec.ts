import { test, expect } from '@playwright/test';

test.use({ storageState: { cookies: [], origins: [] } });

test('the login page offers the local demo accounts and signs in with one choice', async ({ page }) => {
	await page.goto('/login?password');
	// collapsed under a quiet link below the email and password form
	await page.getByRole('button', { name: 'Demo sign-in' }).click();
	// first the company, then the role in it
	const company = page.getByLabel('Company');
	await expect(company).toBeVisible();
	await expect(page.getByLabel('Role')).toBeDisabled();
	// the page never receives a password
	const listed = await (await page.request.get('/api/dev-login')).text();
	expect(listed).not.toMatch(/password/i);
	const value = await company.locator('option', { hasText: 'Azirra Basin Energy' }).getAttribute('value');
	await company.selectOption(value!);
	const role = page.getByLabel('Role');
	await expect(role).toBeEnabled();
	await expect(role.locator('option', { hasText: 'Sahra' })).toHaveCount(0);
	const admin = await role.locator('option', { hasText: 'Administrator' }).getAttribute('value');
	await role.selectOption(admin!);
	await expect(page).not.toHaveURL(/\/login/, { timeout: 20_000 });
});
