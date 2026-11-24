import { test, expect } from '@playwright/test';

test('Tests shows the skill tests: each skill with its cases, last result and rubric', async ({ page }) => {
	await page.goto('/tests');
	await page.getByRole('tab', { name: 'Skill tests' }).click();
	for (const skill of ['AI Insights', 'Report narrative', 'Canvas writing']) {
		const card = page.getByRole('region', { name: `${skill} tests` });
		await expect(card).toBeVisible();
		await expect(card.getByRole('button', { name: /Run tests|Run again|Running/ })).toBeVisible();
		await expect(card.getByText('What the judge scores')).toBeVisible();
	}
	const api = await (await page.request.get('/api/tests/skill-evals')).json();
	expect(Object.keys(api.skills)).toEqual(['insights', 'report', 'canvas']);
	expect(api.pass_rule).toMatch(/≥ 4/);
});
