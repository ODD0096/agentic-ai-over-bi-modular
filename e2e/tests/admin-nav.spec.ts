import { test, expect, type Page } from '@playwright/test';
import { watchErrors } from './helpers';

/* The Admin navigation (Governance master spec, section 2; docs/architecture/admin-navigation.md): ten top-level
   groups, Governance with exactly six destinations, page-level tabs instead of a third level, every old URL working. */

const as = async (page: Page, key: string) => {
	await page.goto('about:blank');
	await page.context().clearCookies();
	await page.goto('/login');
	const s = await page.evaluate(
		async (k) => (await fetch('/api/dev-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) })).status,
		key,
	);
	expect(s).toBe(200);
};

test.use({ storageState: { cookies: [], origins: [] } });

const GROUPS = ['Overview', 'Modules', 'People & Identity', 'AI Studio', 'Work', 'Predictions', 'Data', 'Governance', 'Adoption & Feedback', 'Platform Settings'];
const GOVERNANCE = ['Governance Overview', 'AI & Agent Governance', 'Model Governance', 'Quality & Evaluations', 'Monitoring & Observability', 'Audit & Controls'];

test('the sidebar has the ten groups and Governance opens to six destinations', async ({ page }) => {
	const errors = watchErrors(page);
	await as(page, 'admin');
	await page.goto('/admin');
	const nav = page.getByRole('navigation', { name: 'Admin sections' });
	for (const g of GROUPS) await expect(nav.getByText(g, { exact: true }).first()).toBeVisible();
	const gov = nav.getByRole('button', { name: 'Governance' });
	await expect(gov).toHaveAttribute('aria-expanded', 'false');
	await gov.click();
	await expect(gov).toHaveAttribute('aria-expanded', 'true');
	const items = page.locator('#admin-nav-governance a');
	await expect(items).toHaveText(GOVERNANCE);
	// no third level and no rows for moved screens
	await expect(nav.getByRole('link', { name: 'AI refresh' })).toHaveCount(0);
	await expect(nav.getByRole('link', { name: 'Morning brief' })).toHaveCount(0);
	expect(errors, errors.join('\n')).toEqual([]);
});

test('the active group is open and the keyboard moves through the sidebar', async ({ page }) => {
	await as(page, 'admin');
	await page.goto('/admin/governance/models');
	const nav = page.getByRole('navigation', { name: 'Admin sections' });
	await expect(nav.getByRole('button', { name: 'Governance' })).toHaveAttribute('aria-expanded', 'true');
	await expect(nav.getByRole('link', { name: 'Model Governance' })).toHaveAttribute('aria-current', 'page');
	const studio = nav.getByRole('button', { name: 'AI Studio' });
	await studio.focus();
	await page.keyboard.press('ArrowRight');
	await expect(studio).toHaveAttribute('aria-expanded', 'true');
	await page.keyboard.press('ArrowDown');
	await expect(nav.getByRole('link', { name: 'Agent Store' })).toBeFocused();
});

test('old URLs keep working: AI refresh redirects to its Governance tab', async ({ page }) => {
	await as(page, 'admin');
	await page.goto('/admin/ai-refresh');
	await expect(page).toHaveURL(/\/admin\/governance\/ai-agents\?tab=ai-refresh$/);
	await expect(page.getByRole('heading', { level: 1, name: 'AI refresh' })).toBeVisible();
	await expect(page.getByRole('link', { name: 'AI Refresh' })).toHaveAttribute('aria-current', 'page');
	for (const url of ['/settings/predictive/governance', '/admin/morning-brief', '/admin/agents', '/settings/users']) {
		const r = await page.goto(url);
		expect(r?.status(), url).toBe(200);
	}
	await page.goto('/admin/morning-brief');
	await expect(page.getByRole('navigation', { name: 'AI Cockpit settings' }).getByRole('link', { name: 'Morning brief' })).toHaveAttribute('aria-current', 'page');
});

test('a governance tab is a page-level tab and shows no invented figure', async ({ page }) => {
	await as(page, 'admin');
	await page.goto('/admin/governance/monitoring');
	await expect(page.getByRole('heading', { level: 1, name: 'Monitoring & Observability' })).toBeVisible();
	const tabs = page.getByRole('navigation', { name: 'Monitoring & Observability tabs' });
	await tabs.getByRole('link', { name: 'Traces' }).click();
	await expect(page).toHaveURL(/tab=traces/);
	await expect(page.getByRole('region', { name: 'Not built yet' })).toContainText('NOT_VERIFIED');
});

test('the sidebar fits a 390 px screen without page scroll', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await as(page, 'admin');
	await page.goto('/admin/governance/audit');
	const w = await page.evaluate(() => document.documentElement.scrollWidth);
	expect(w).toBeLessThanOrEqual(390);
	await expect(page.getByRole('link', { name: 'Audit & Controls' })).toBeInViewport();
});
