import { test, expect } from '@playwright/test';

test('Personalization chooses who makes the PowerPoint: the AI with SlidePoise (agent, images) or the template', async ({ page }) => {
	await page.goto('/personalize#answers');
	const slides = page.locator('#slides');
	await expect(slides.getByRole('heading', { name: 'PowerPoint report' })).toBeVisible();
	await expect(slides.getByText('Who makes the deck')).toBeVisible();
	await expect(slides.getByText('Agent', { exact: true })).toBeVisible();
	await expect(slides.getByText(/Codex · ready on this Mac|Codex · not set up/)).toBeVisible({ timeout: 20_000 });
	await expect(slides.getByText('Image generation')).toBeVisible();
	// the API lists which agents can make decks on the host
	const agents = await (await page.request.get('/api/ecl-dashboard/report/ai-deck-agents')).json();
	expect(agents).toHaveProperty('codex');
});

test('a finished AI deck is offered only with its figure check', async ({ page }) => {
	const job = await (await page.request.get('/api/ecl-dashboard/report/ai-deck/1')).json();
	test.skip(job.status !== 'ready', 'no finished AI deck in this workspace');
	expect(job.checks.ok).toBe(true);
	expect(job.checks.not_in_data).toEqual([]);
	const file = await page.request.get('/api/ecl-dashboard/report/ai-deck/1/file');
	expect(file.ok()).toBeTruthy();
	expect(file.headers()['content-type']).toContain('presentationml');
});
