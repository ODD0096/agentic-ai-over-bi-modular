import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* From a proposed forecast to a tested model on the synthetic Azirra tenant, in the studio's own steps (owner, 19 Nov
   2026: no wizard pop-up): the scan card opens 02 Configure, "Save & test model" saves, approves with a reason and
   tests, and the studio moves to Test & drivers. The test defines its own target (fleet diesel, five years of history)
   so it does not use up the demo's opportunities. Also: drivers per month. */

test.use({ storageState: { cookies: [], origins: [] } });
test.setTimeout(240_000);

const as = async (page: Page, key: string) => {
	// signed out first: the login page moves a signed-in session on at once
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const s = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(s).toBe(200);
};

test('a proposed forecast is configured in the studio and tested, without a wizard', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra');
	const name = 'Fleet diesel';
	const res = await page.request.post('/api/predict/candidates', {
		data: {
			name,
			business_definition: 'Average diesel issued per day in each month, all depots, litres/day.',
			table: 'fleet_ops.fuel_issue_daily',
			date_column: 'issue_date',
			measure_column: 'diesel_litres',
			aggregation: 'sum',
			semantics: 'flow',
			per_day: true,
			unit: 'litres/day',
			horizon_months: 6,
		},
	});
	expect(res.status()).toBe(200);
	const cand = await res.json();
	expect(cand.feasibility.pretest).toBeTruthy();

	// no wizard pop-up (owner, 19 Nov 2026): the scan card opens the studio's 02 Configure, as in the reference
	await page.goto('/settings/predictive?tab=discover');
	await page.getByRole('button', { name: `Configure: ${name}` }).first().click();
	await expect(page).toHaveURL(new RegExp(`tab=configure&c=${cand.id}`));
	await expect(page.getByRole('dialog')).toHaveCount(0);
	const setup = page.getByRole('region', { name: 'Business setup' });
	await expect(setup).toContainText('Owner required');
	await setup.getByLabel('Business purpose *').fill('Fuel budgets and depot deliveries for the next six months.');
	await setup.getByLabel('Business owner *').selectOption({ label: 'Leena Haddad' });
	await expect(setup).toContainText('Owner selected');
	// the forecast profile: the measured history and the pre-test on the data
	await expect(page.getByRole('region', { name: 'Forecast profile' })).toContainText('months of history');
	await expect(page.getByRole('region', { name: 'Pre-test on your data' })).toContainText('Baseline');
	// drivers: measures from other sources that move with this one
	const drivers = page.getByRole('region', { name: 'Drivers' });
	await expect(drivers.getByRole('checkbox').first()).toBeVisible({ timeout: 60_000 });
	await drivers.getByRole('checkbox').first().check();
	// one header action: save, approve with a reason (an administrator here), test
	await page.getByRole('button', { name: 'Save & test model →' }).first().click();
	// below the pre-test criteria the API asks a reason to build anyway; then the approval asks its own
	const ask = page.getByRole('dialog').first();
	await expect(ask).toBeVisible({ timeout: 30_000 });
	if ((await ask.getAttribute('aria-label'))?.startsWith('A reason is needed')) {
		await ask.getByLabel('Reason').fill('Fuel planning needs a number even if a simple rule is close.');
		await ask.getByRole('button', { name: /Save with this reason/ }).click();
	}
	const approve = page.getByRole('dialog', { name: /^Approve / });
	await approve.getByLabel('Reason').fill('Target, horizon, owner and criteria agreed with the depots.');
	await approve.getByRole('button', { name: 'Approve and test' }).click();
	// the studio moves on to Test & drivers for the new prediction
	await expect(page).toHaveURL(/tab=experiments&p=\d+/, { timeout: 30_000 });
	await expect(page.getByRole('heading', { level: 1, name: 'See the model. Understand its drivers.' })).toBeVisible();
	await expect(page.getByRole('region', { name: 'Model test summary' }).first()).toBeVisible({ timeout: 180_000 });
	// tidy: the test leaves no wizard in progress (the demo reseed removes its prediction)
	await page.request.post(`/api/predict/insights/wizards/${cand.id}/finish`);
	expect(errors, errors.join('\n')).toEqual([]);
});

test('drivers per month: every month shows what each input contributed', async ({ page }) => {
	await as(page, 'azirra_owner');
	await page.goto('/forecasts');
	await page.getByRole('button', { name: 'Drivers', exact: true }).click();
	const tl = page.getByRole('img', { name: 'Drivers per month' });
	await expect(tl).toBeVisible({ timeout: 30_000 });
	await expect(page.getByRole('group', { name: 'Show or hide drivers' }).getByRole('button').first()).toBeVisible();
	await tl.scrollIntoViewIfNeeded();
	const box = await tl.boundingBox();
	await tl.hover({ position: { x: box!.width * 0.95, y: box!.height / 2 } });
	await expect(page.getByRole('status').filter({ hasText: 'forecast' }).first()).toBeVisible();
});

test('a driver model explains its forecast by its drivers: ranked, per month and why', async ({ page }) => {
	// the Drivers tab of the Forecasts page (three cards, 8 Nov 2026); the scatter of each driver against the forecast
	// lives in the model's own view (Predictions -> Models) and the wizard
	await as(page, 'azirra_owner');
	await page.goto('/forecasts');
	await page.getByRole('navigation', { name: 'Forecast catalog' }).getByRole('button', { name: /Site power forecast with drivers/ }).click();
	await page.getByRole('button', { name: 'Drivers', exact: true }).click();
	const ranked = page.getByRole('region', { name: 'What drives this forecast?' });
	await expect(ranked).toBeVisible({ timeout: 60_000 });
	await expect(ranked).toContainText('Outside temperature');
	await expect(page.getByRole('img', { name: 'Drivers per month' })).toBeVisible();
	await expect(page.getByRole('region', { name: 'Why this forecast?' })).toBeVisible();
});
