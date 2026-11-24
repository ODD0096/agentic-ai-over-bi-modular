import { test, expect } from '@playwright/test';
import { watchErrors } from './helpers';

const SCREENS: [string, RegExp][] = [
	['/plugins', /Plugins/i],
	['/automations', /Automations/i],
	['/tests', /Tests/i],
	['/spaces', /Spaces/i],
	['/personalize', /Personalization/i],
	['/data', /data/i],
];

test.describe('Every screen opens cleanly', () => {
	for (const [route, title] of SCREENS) {
		test(`${route}`, async ({ page }) => {
			const errors = watchErrors(page);
			const res = await page.goto(route);
			expect(res?.status()).toBeLessThan(400);
			await expect(page.locator('h1').first()).toHaveText(title);
			await page.waitForTimeout(1500);
			expect(errors, errors.join('\n')).toEqual([]);
		});
	}

	test('Tests has the user criteria rubric', async ({ page }) => {
		await page.goto('/tests');
		await page.getByRole('tab', { name: /User criteria/ }).click();
		for (const c of ['Answer Relevance', 'Factual Accuracy', 'Insight Quality']) await expect(page.getByText(c).first()).toBeVisible();
	});
});
