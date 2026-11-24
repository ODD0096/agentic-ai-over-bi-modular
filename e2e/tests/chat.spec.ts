import { test, expect } from '@playwright/test';
import { watchErrors } from './helpers';

test.describe('Chat', () => {
	test('answers a question in the ChatGPT style, saves it to the canvas and takes a rating', async ({ page }) => {
		const errors = watchErrors(page);
		await page.goto('/chat');
		await expect(page.locator('.ff-home-dot img')).toBeVisible(); // the agent's figure on the home screen
		await page.getByPlaceholder(/Ask about your ECL portfolio/).fill('What is the total ECL by IFRS 9 stage at the latest snapshot?');
		await page.keyboard.press('Enter');

		// while it works: one line with the step and a timer, which opens to show the steps
		const working = page.getByRole('button', { name: /^Working:/ });
		await expect(working).toBeVisible({ timeout: 30_000 });
		await expect(working).toContainText(/\d+s/);
		await working.click();
		await expect(working).toHaveAttribute('aria-expanded', 'true');

		// the answer arrives with its quiet action row
		const actions = page.getByRole('toolbar', { name: 'Answer actions' }).last();
		await expect(actions).toBeVisible({ timeout: 170_000 });
		await expect(actions.getByRole('button', { name: 'Copy' })).toBeVisible();
		await expect(actions.getByRole('button', { name: 'Share' })).toBeVisible();
		// the answer states the figures (written after the query ran), not only how the query works
		await expect(page.locator('.ff-answer').first()).toContainText(/\$[\d.,]+[KMB]?/, { timeout: 60_000 });
		// stages are named, never a bare 1, 2, 3
		await expect(page.getByText('Stage 1').first()).toBeVisible({ timeout: 60_000 });

		// save to the canvas: it appears in the page on the right
		// the save action appears once the whole turn (text, then the visual) is in
		const save = page.getByRole('toolbar', { name: 'Answer actions' }).last().getByRole('button', { name: /Save(d)? to canvas/ });
		await expect(save).toBeVisible({ timeout: 170_000 });
		// one action row for the whole answer (text and chart), not one per part; no "Interactive" label
		await expect(page.getByRole('toolbar', { name: 'Answer actions' })).toHaveCount(1);
		await expect(page.getByText('Interactive', { exact: true })).toHaveCount(0);
		// follow-ups: whole questions in at most two rows
		const chips = page.getByRole('group', { name: 'Follow-up questions' }).getByRole('button');
		await expect(chips.first()).toBeVisible({ timeout: 90_000 });
		const tops = new Set<number>();
		for (const c of await chips.all()) {
			tops.add(Math.round((await c.boundingBox())!.y));
			expect(await c.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
		}
		expect(tops.size).toBeLessThanOrEqual(2);
		await save.click();
		await expect(save).toHaveText(/Saved to canvas/);
		await expect(page.locator('.ProseMirror [data-ecl-answer], .ProseMirror [data-node-view-wrapper]').last()).toBeVisible({ timeout: 30_000 });

		// a thumbs-up is stored
		await page.locator('[aria-label*="helpful" i], [aria-label*="Good" i], [aria-label*="Thumbs up" i]').last().click();
		expect(errors, errors.join('\n')).toEqual([]);
	});
});
