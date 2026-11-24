import { test, expect } from '@playwright/test';

test('tasks report how long a run usually takes, from finished runs only', async ({ page }) => {
	await page.goto('/tasks');
	const res = await page.request.get('/api/agent-tasks?scope=all');
	expect(res.ok()).toBeTruthy();
	const body = await res.json();
	expect(body).toHaveProperty('expected');
	if (body.expected !== null) {
		expect(body.expected.seconds).toBeGreaterThan(0);
		expect(body.expected.runs).toBeGreaterThan(0);
	}
});
