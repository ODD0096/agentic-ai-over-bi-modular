import { test, expect } from '@playwright/test';
import { noHorizontalScroll, watchErrors } from './helpers';

/* Admin → Modules shows the product catalogue (ADR-0001): nine business modules, 52 features, each with the status
   the server derives from the module folders. Nothing on it claims "Verified running". Screenshots at the three
   viewports of the design pipeline go to docs/verification/product-catalogue/, and each is compared with its reviewed
   baseline (docs/design/references/manifest.yaml): a visual change fails the test until a person approves it. */

const SHOTS = '../docs/verification/product-catalogue';

test('Admin → Modules lists the nine modules and 52 features with derived statuses', async ({ page }) => {
	const errors = watchErrors(page);
	await page.goto('/admin/modules');
	const cat = page.getByRole('region', { name: 'Product catalogue' });
	await expect(cat).toBeVisible();
	await expect(cat).toContainText('9 modules, 52 features');
	await expect(cat.locator('details[data-module]')).toHaveCount(9);
	await expect(cat.locator('tr[data-feature]')).toHaveCount(52);

	const fpa = cat.locator('details[data-module="budgeting_fpa"]');
	await fpa.locator('summary').click();
	await expect(fpa.locator('tr[data-feature="budgeting_fpa.forecasting"]')).toContainText('Partly built');
	await expect(fpa.locator('tr[data-feature="budgeting_fpa.forecasting"]')).toContainText('budgeting_fpa');
	const p2p = cat.locator('details[data-module="procure_to_pay"]');
	await p2p.locator('summary').click();
	await expect(p2p.locator('tr[data-feature="procure_to_pay.accounts_payable"]')).toContainText('Catalogued');
	await expect(cat).not.toContainText('Verified running');

	// the baselines show one open module, so the section fits its scroll box at every size, and no hovered row
	await p2p.locator('summary').click();
	await page.mouse.move(0, 0);

	for (const [name, w, h] of [['1440x900', 1440, 900], ['1280x760', 1280, 760], ['390x844', 390, 844]] as const) {
		await page.setViewportSize({ width: w, height: h });
		await cat.scrollIntoViewIfNeeded();
		await noHorizontalScroll(page);
		await cat.screenshot({ path: `${SHOTS}/catalogue-${name}.png` });
		await expect(cat).toHaveScreenshot(`catalogue-${name}.png`);
	}
	expect(errors).toEqual([]);
});
