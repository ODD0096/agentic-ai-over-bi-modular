import { test, expect } from '@playwright/test';

test.describe('Agent tasks', () => {
	// Open (18 Nov 2026): /tasks now opens Work (the old agent task list was folded into it, owner 12 Nov 2026), and
	// "New item" creates a work item owned by a person; handing work to an agent goes through Work's agent lanes. This
	// end-to-end run (an agent writes the report, the task waits for review) needs rewriting for that flow.
	test.fixme('hand a report task to the agent and follow it to review', async ({ page }) => {
		test.setTimeout(420_000);
		await page.goto('/tasks');
		await expect(page.getByRole('heading', { name: 'Tasks', level: 1 })).toBeVisible();
		await page.getByRole('button', { name: /^New task/ }).first().click();
		const dialog = page.getByRole('dialog', { name: 'New task' });
		await expect(dialog).toBeVisible();
		await dialog.getByPlaceholder('What should be done?').fill('E2E: Stage 3 in the GCC since 31 Aug 2026');
		await dialog
			.getByPlaceholder(/Details:/)
			.fill('Short report on how Stage 3 exposure and ECL changed in the GCC from 31 Aug 2026 to 30 Nov 2026, with the three largest drivers. Draft an email to the CRO with the headline.');
		await dialog.getByLabel('Assignee').selectOption({ label: await dialog.getByLabel('Assignee').locator('option').first().innerText() });
		await dialog.getByRole('button', { name: /Create and start|Create task/ }).click();

		// the agent works: its activity appears, then the task waits for review with its deliverables
		const drawer = page.getByRole('complementary', { name: 'Task' }).or(page.locator('main'));
		await expect(page.getByText('Activity').first()).toBeVisible({ timeout: 60_000 });
		await expect(page.getByText(/Waiting for your review/)).toBeVisible({ timeout: 360_000 });
		await expect(drawer.getByText(/SQL|sql/).first()).toBeVisible();
		await expect(page.getByRole('button', { name: 'Approve' })).toBeVisible();
	});
});
