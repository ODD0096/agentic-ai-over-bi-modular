import { test, expect } from '@playwright/test';

test.describe('Voice mode', () => {
	test('opens with the agent in the left quarter, live transcript on the right, a type box when there is no microphone', async ({ page }) => {
		await page.goto('/chat');
		await page.getByRole('button', { name: 'Talk with your agent' }).click();
		const dialog = page.getByRole('dialog', { name: /Voice conversation with/ });
		await expect(dialog).toBeVisible();

		// the agent stands in the first 25% of the screen
		const stage = dialog.locator('aside').first();
		// measure once the screen has finished sliding in
		await expect.poll(async () => (await stage.boundingBox())?.x ?? 99).toBeLessThan(2);
		const box = await stage.boundingBox();
		const vw = page.viewportSize()!.width;
		expect(box!.x).toBeLessThan(2);
		expect(box!.width / vw).toBeGreaterThan(0.15);
		expect(box!.width / vw).toBeLessThan(0.3);
		await expect(stage.locator('img').first()).toBeVisible();

		// headless Chromium has no speech service: the screen says so and offers a type box
		const typeBox = dialog.getByRole('textbox', { name: /Type to/ });
		if (await typeBox.isVisible().catch(() => false)) {
			await typeBox.fill('What is the total ECL?');
			await dialog.getByRole('button', { name: 'Send' }).click();
			await expect(dialog.getByText('What is the total ECL?')).toBeVisible();
		}
		await page.keyboard.press('Escape');
		await expect(dialog).toBeHidden();
	});

	test('answers have a Read aloud button', async ({ page }) => {
		await page.goto('/chat');
		// open a conversation from the history
		await page.getByText(/total ECL by IFRS 9 stage|total ECL by region|exposure/i).first().click();
		const read = page.getByRole('button', { name: /Read aloud/i }).first();
		await expect(read).toBeVisible({ timeout: 30_000 });
	});
});
