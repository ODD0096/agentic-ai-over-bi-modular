import { test, expect } from '@playwright/test';

const ROUTES = ['/ecl-risk', '/chat', '/personalize', '/spaces', '/automations', '/plugins', '/tests', '/tasks'];

test.describe('No third-party names in the product', () => {
	for (const route of ROUTES) {
		test(`${route} shows no OpenUI, Open Intelligent UI, NVIDIA or dots`, async ({ page }) => {
			await page.goto(route);
			await page.waitForTimeout(2000);
			const text = await page.evaluate(() => document.body.innerText + ' ' + document.title);
			expect(text).not.toMatch(/OpenUI|Open Intelligent UI|NVIDIA|Nvidia|Auto Ontology|\bdots?\b/i);
		});
	}
	test('the favicon is the app’s own mark', async ({ request }) => {
		const svg = await (await request.get('/favicon.svg')).text();
		expect(svg).toContain('#5A00DB');
	});
});
