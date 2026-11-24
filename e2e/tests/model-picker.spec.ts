import { test, expect } from '@playwright/test';

test('the chat box picks the model and reasoning, and sends them with the question', async ({ page }) => {
	// tall enough that the reasoning menu fits level with its model (on a short screen it is lifted to stay visible)
	await page.setViewportSize({ width: 1440, height: 1200 });
	await page.goto('/chat');
	await page.evaluate(() => localStorage.removeItem('ecl.chat.model'));
	await page.reload();
	const pill = page.getByRole('button', { name: /Sonnet 5\.5 · Medium/ });
	await expect(pill).toBeVisible();
	await pill.click();
	const pop = page.getByRole('dialog', { name: 'Model and reasoning' });
	await expect(pop.getByRole('radiogroup', { name: 'Claude' }).getByRole('radio')).toHaveCount(3);
	// hover a model: its reasoning levels open beside it, the default marked Recommended
	await pop.getByRole('radio', { name: 'Claude Haiku 5.5' }).hover();
	const levels = pop.getByRole('menu', { name: 'Reasoning for Claude Haiku 5.5' });
	await expect(levels).toBeVisible();
	await expect(levels.getByText('Recommended')).toBeVisible();
	// the reasoning menu opens to the right of the list, level with the model
	const row = await pop.getByRole('radio', { name: 'Claude Haiku 5.5' }).boundingBox();
	const sub = await levels.boundingBox();
	expect(sub!.x).toBeGreaterThan(row!.x + row!.width - 4);
	// level with the model where it fits; lifted to stay on screen when the list is long: always beside the row and fully visible
	expect(sub!.y).toBeLessThanOrEqual(row!.y + row!.height);
	expect(sub!.y + sub!.height).toBeGreaterThanOrEqual(row!.y);
	expect(sub!.y + sub!.height).toBeLessThanOrEqual((page.viewportSize()?.height ?? 1200) + 1);
	await levels.getByRole('menuitemradio', { name: /^Low/ }).click();
	await expect(page.getByRole('button', { name: /Haiku 5\.5 · Low/ })).toBeVisible();
	// the question carries the choice (the run itself is not needed for this test)
	let sent: Record<string, unknown> | null = null;
	await page.route('**/api/chat/completions', async (route) => {
		sent = route.request().postDataJSON();
		await route.abort();
	});
	await page.getByPlaceholder(/Ask about your ECL portfolio/).fill('What is the total ECL?');
	await page.keyboard.press('Enter');
	await expect.poll(() => sent?.model).toBe('pick~claude~haiku~low');
	await page.evaluate(() => localStorage.removeItem('ecl.chat.model'));
});

test('moving the mouse across to a side menu keeps it open (reasoning and More models)', async ({ page }) => {
	await page.goto('/chat');
	await page.getByRole('button', { name: /· (Low|Medium|High|Max|Extra|Ultra)/ }).click();
	const pop = page.getByRole('dialog', { name: 'Model and reasoning' });
	// to the reasoning menu, slowly, through the gap
	await pop.getByRole('radio', { name: 'Claude Opus 5.5' }).hover();
	const high = pop.getByRole('menu', { name: 'Reasoning for Claude Opus 5.5' }).getByRole('menuitemradio', { name: /^High/ });
	const box = (await high.boundingBox())!;
	await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 25 });
	await expect(high).toBeVisible();
	// to More models and into its list
	await pop.getByRole('button', { name: /More models/ }).hover();
	const sol = pop.getByRole('radiogroup', { name: 'More GPT models' }).getByRole('radio', { name: 'GPT-6-Sol' });
	const b2 = (await sol.boundingBox())!;
	await page.mouse.move(b2.x + b2.width / 2, b2.y + b2.height / 2, { steps: 25 });
	await expect(sol).toBeVisible();
	await page.keyboard.press('Escape');
});
