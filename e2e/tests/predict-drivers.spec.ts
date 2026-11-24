import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* The Drivers tab of a forecast: three cards on the stored explanation of that forecast run. */

const as = async (page: Page, key: string) => {
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const st = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(st).toBe(200);
};
test.use({ storageState: { cookies: [], origins: [] } });

const openDrivers = async (page: Page, name: RegExp) => {
	await page.goto('/forecasts');
	await page.getByRole('navigation', { name: 'Forecast catalog' }).getByRole('button', { name }).click();
	await page.getByRole('button', { name: 'Drivers', exact: true }).click();
};

test('a driver model: ranked drivers, months, and a slider whose waterfall adds up, in step with the months', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'azirra_owner');
	await openDrivers(page, /Site power forecast with drivers/);
	const overall = page.getByRole('region', { name: 'What drives this forecast?' });
	await expect(overall).toBeVisible({ timeout: 120_000 });
	await expect(overall.getByText('Business driver').first()).toBeVisible();
	await expect(overall.getByText('Own history').first()).toBeVisible();
	const why = page.getByRole('region', { name: 'Why this forecast?' });
	const slider = why.getByRole('slider', { name: 'Forecast month' });
	const lastMonth = await slider.getAttribute('aria-valuetext');
	await expect(why.getByRole('note')).toContainText('adds up');
	// the slider moves the explanation
	await slider.focus();
	await page.keyboard.press('Home');
	const first = await slider.getAttribute('aria-valuetext');
	expect(first).not.toBe(lastMonth);
	await expect(why).toContainText(`Forecast · ${first}`);
	await expect(why.getByRole('note')).toContainText('adds up');
	// a forecast month in card 2 moves the slider
	const months = page.getByRole('region', { name: 'How drivers change over time' });
	await months.getByRole('button', { name: `Explain ${lastMonth}` }).click();
	await expect(slider).toHaveAttribute('aria-valuetext', lastMonth!);
	// the month is kept while switching tabs
	await page.keyboard.press('Home');
	await slider.focus();
	await page.keyboard.press('Home');
	const kept = await slider.getAttribute('aria-valuetext');
	await page.getByRole('button', { name: 'Model', exact: true }).click();
	await page.getByRole('button', { name: 'Drivers', exact: true }).click();
	await expect(page.getByRole('region', { name: 'Why this forecast?' }).getByRole('slider')).toHaveAttribute('aria-valuetext', kept!);
	// a driver opens its details
	await overall.getByRole('button', { name: /Outside temperature/ }).click();
	const detail = page.getByRole('region', { name: 'Driver: Outside temperature' });
	await expect(detail).toContainText('weather_service.site_weather_daily');
	expect(errors, errors.join('\n')).toEqual([]);
});

test('a statistical model shows its own components, never business drivers', async ({ page }) => {
	await as(page, 'azirra_owner');
	await openDrivers(page, /^Site power forecast(?! with)/);
	const overall = page.getByRole('region', { name: 'What drives this forecast?' });
	await expect(overall).toContainText('uses no business drivers', { timeout: 120_000 });
	await expect(overall.getByText('Business driver', { exact: true })).toHaveCount(0);
	await expect(overall.getByText('Time-series component').first()).toBeVisible();
	await expect(page.getByRole('region', { name: 'Why this forecast?' }).getByRole('note')).toContainText('adds up');
});

test('an explanation is read from the database for the run, and another organisation cannot read it', async ({ page }) => {
	await as(page, 'azirra_owner');
	const items = (await (await page.request.get('/api/predict/forecasts')).json()) as { id: number; name: string }[];
	const sp = items.find((i) => i.name === 'Site power forecast with drivers')!;
	const ex = await (await page.request.get(`/api/predict/forecasts/${sp.id}`)).json();
	const r = await page.request.get(`/api/predict/insights/runs/${ex.run.id}/explanation`);
	const body = await r.json();
	expect(body.status).toBe('ready');
	expect(body.forecast_run_id).toBe(ex.run.id);
	for (const p of body.periods.filter((x: { kind: string }) => x.kind === 'forecast')) expect(p.reconciles).toBe(true);
	await as(page, 'admin');
	expect([403, 404]).toContain((await page.request.get(`/api/predict/insights/runs/${ex.run.id}/explanation`)).status());
});
