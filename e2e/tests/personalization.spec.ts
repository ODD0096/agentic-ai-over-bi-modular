import { test, expect } from '@playwright/test';

test.describe('Personalization', () => {
	test('one agent with ten 3D figures, tools that can be switched, currency applied everywhere', async ({ page }) => {
		await page.goto('/personalize');
		await expect(page.getByRole('heading', { name: 'Your agent' })).toBeVisible();
		await expect(page.getByRole('radiogroup', { name: 'Look' }).getByRole('radio')).toHaveCount(10);

		// as ChatGPT's settings: one part at a time, chosen on the left
		const parts = page.getByRole('navigation', { name: 'Personalization' });
		for (const part of ['Agent', 'How it answers', 'Skills', 'About you', 'Visuals', 'Memory']) await expect(parts.getByRole('link', { name: part, exact: true })).toBeVisible();
		await expect(parts.getByRole('link', { name: 'Agent', exact: true })).toHaveAttribute('aria-current', 'page');
		await parts.getByRole('link', { name: 'How it answers', exact: true }).click();
		await expect(page).toHaveURL(/#settings/);
		await expect(page.getByRole('heading', { name: 'Your agent' })).toBeHidden();

		// a tool permission persists
		const email = page.getByRole('switch', { name: 'Prepare emails' });
		const before = await email.isChecked();
		await email.click();
		await expect(page.getByRole('status')).toHaveText(/Saved/);
		await page.reload();
		await expect(page.getByRole('switch', { name: 'Prepare emails' })).toBeChecked({ checked: !before });
		await page.getByRole('switch', { name: 'Prepare emails' }).click(); // back as it was
		await expect(page.getByRole('status')).toHaveText(/Saved/);

		// display currency: AED at the official peg, applied on the dashboard
		await page.getByLabel('Display currency').selectOption('AED');
		await expect(page.getByRole('status')).toHaveText(/Saved/);
		await page.context().addCookies([{ name: 'ecl_ccy', value: 'AED', url: 'http://localhost:3000' }]);
		await page.goto('/ecl-risk');
		await expect(page.getByText(/AED [\d.]+[MB]/).first()).toBeVisible();
		const dollars = await page.evaluate(() => (document.body.innerText.match(/\$\d/g) ?? []).length);
		expect(dollars).toBe(0);
		// back to USD
		await page.request.put('/api/me/profile', { data: { settings: { currency: 'USD' } } });
		await page.context().addCookies([{ name: 'ecl_ccy', value: 'USD', url: 'http://localhost:3000' }]);
	});
});
