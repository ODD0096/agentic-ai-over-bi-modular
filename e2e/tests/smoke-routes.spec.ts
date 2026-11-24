import { test, expect } from '@playwright/test';
import { watchErrors } from './helpers';

/* Frontend refactor safety net (docs/frontend-refactor/phase-00-baseline.md): every static page route renders for the
   signed-in test administrator, answers below 400, raises no page error and shows content. Dynamic routes
   ([id], [token], [section]) need a record and are covered by the feature specs. Run: npx playwright test smoke-routes */

export const STATIC_ROUTES = [
	'/home', '/chat', '/dashboards', '/dashboards/actuals-variance', '/dashboards/budget-control', '/dashboards/planning',
	'/dashboards/peer-benchmarking', '/ecl-risk', '/forecasts', '/models', '/reports', '/work', '/work/cockpit', '/tasks',
	'/automations', '/projects', '/spaces', '/widgets', '/plugins', '/personalize', '/processes/new', '/analysis',
	'/analytics', '/exploration', '/discovery', '/terms', '/data', '/data-model', '/tests', '/account/api-tokens',
	'/settings', '/settings/agent-settings', '/settings/connections', '/settings/dashboards', '/settings/import-export',
	'/settings/pii', '/settings/predictive', '/settings/predictive/governance', '/settings/rules',
	'/settings/semantic-compilation', '/settings/semantic-input', '/settings/sso', '/settings/tags', '/settings/users',
	'/settings/zones', '/admin', '/admin/agents', '/admin/ai-governance', '/admin/ai-refresh', '/admin/brand',
	'/admin/cockpit', '/admin/dashboards', '/admin/data-feed', '/admin/data-flow', '/admin/data-operations',
	'/admin/design-system', '/admin/feedback', '/admin/fpa', '/admin/governance', '/admin/metrics', '/admin/modules',
	'/admin/morning-brief', '/admin/people', '/admin/processes', '/admin/prompts', '/admin/skills', '/admin/tools',
	'/admin/widgets', '/admin/work-monitor', '/admin/work-policies', '/admin/work-roles',
];

const ERROR_TEXT = /Application error|Internal Server Error|This page couldn.?t load|Unhandled Runtime Error/i;

test.setTimeout(45_000);

for (const route of STATIC_ROUTES) {
	test(`@smoke ${route} renders`, async ({ page }) => {
		const errors = watchErrors(page);
		// the app polls and prefetches, so the network never goes idle: wait for the page itself and its content
		const response = await page.goto(route, { waitUntil: 'load' });
		await expect.poll(async () => (await page.locator('body').innerText()).trim().length, { timeout: 20_000 }).toBeGreaterThan(0);
		expect(response?.status(), `${route} status`).toBeLessThan(400);
		expect(new URL(page.url()).pathname, 'not bounced to login').not.toMatch(/^\/login/);
		const text = (await page.locator('body').innerText()).trim();
		expect(text.length, 'page has content').toBeGreaterThan(0);
		expect(text).not.toMatch(ERROR_TEXT);
		expect(errors.filter((e) => e.startsWith('pageerror')), 'no page errors').toEqual([]);
	});
}
