import { test, expect } from '@playwright/test';
import { latinLeft, noHorizontalScroll } from './helpers';

test.use({ viewport: { width: 375, height: 812 } });

const ROUTES = ['/ecl-risk', '/chat', '/personalize', '/spaces', '/automations', '/tasks', '/plugins', '/tests'];

test.describe('Arabic on a phone', () => {
	test.beforeEach(async ({ page }) => {
		await page.context().addCookies([{ name: 'ecl_lang', value: 'ar', url: 'http://localhost:3000' }]);
	});
	test.afterEach(async ({ page }) => {
		await page.context().addCookies([{ name: 'ecl_lang', value: 'en', url: 'http://localhost:3000' }]);
	});

	for (const route of ROUTES) {
		test(`${route} reads right to left in Arabic and fits 375 px`, async ({ page }) => {
			await page.goto(route);
			await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
			await page.waitForTimeout(2500);
			await noHorizontalScroll(page);
			// new words are translated once and stored: give the first visit a moment
			await expect.poll(async () => (await latinLeft(page)).length, { timeout: 45_000, intervals: [2000] }).toBeLessThanOrEqual(3);
		});
	}
});
