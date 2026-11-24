import { test, expect } from '@playwright/test';
import { watchErrors } from './helpers';

// The bank's credit-risk dashboard, on the shared dashboard engine (the Credit risk module).
test.describe('Dashboard', () => {
	test('shows the credit-risk portfolio, its periods and an analysis in the glass pop-up, without verdict badges', async ({ page }) => {
		const errors = watchErrors(page);
		await page.goto('/ecl-risk');
		await expect(page).toHaveURL(/\/dashboards\/credit-risk/);
		const periods = page.getByRole('radiogroup', { name: 'Period' });
		for (const p of ['MoM', '3M', 'QTD', 'YTD']) await expect(periods.getByRole('radio', { name: p, exact: true })).toBeVisible({ timeout: 60_000 });
		// no verdict badges next to the title (product owner, 8 Nov 2026)
		await expect(page.getByText('Coverage band')).toHaveCount(0);
		await expect(page.getByText('Risk level')).toHaveCount(0);
		await expect(page.locator('[class*="__kpiLabel"]').first()).toHaveText('ECL');
		await periods.getByRole('radio', { name: 'YTD', exact: true }).click();
		await expect(periods.getByRole('radio', { name: 'YTD', exact: true })).toBeChecked();
		// a tile opens its analysis in the centred glass pop-up (owner, 12 Nov 2026)
		await page.getByRole('button', { name: 'Analyse ECL by country' }).click();
		const pop = page.getByRole('dialog').first();
		await expect(pop.getByRole('heading', { name: 'ECL by country' })).toBeVisible();
		await expect(pop.getByRole('heading', { name: 'AI Insights' })).toBeVisible({ timeout: 150_000 });
		await expect(pop.getByRole('heading', { name: 'Recommended actions' })).toBeVisible();
		await page.keyboard.press('Escape');
		expect(errors, errors.join('\n')).toEqual([]);
	});

	// CLAUDE.md hard rule 2: beside the title, the compared period (back on 18 Nov 2026 after 5e3fc8be dropped it)
	test('the header names the compared period, and YTD compares with the year end', async ({ page }) => {
		await page.goto('/dashboards/credit-risk');
		const window = page.getByLabel('Compared period');
		await expect(window).toHaveText(/^30 Nov 2026 vs \d{1,2} \w{3,4} 2026$/, { timeout: 60_000 });
		await page.getByRole('radiogroup', { name: 'Period' }).getByRole('radio', { name: 'YTD', exact: true }).click();
		await expect(window).toHaveText('30 Nov 2026 vs 31 Dec 2025');
	});

	test('exports the dashboard as a PowerPoint deck', async ({ page }) => {
		await page.goto('/dashboards/credit-risk');
		const res = await page.request.get('/api/packs/export/pptx?dashboards=credit-risk&period=qtd', { timeout: 170_000 });
		expect(res.status()).toBe(200);
		expect(res.headers()['content-type']).toContain('presentationml');
		expect((await res.body()).byteLength).toBeGreaterThan(30_000);
	});
});
