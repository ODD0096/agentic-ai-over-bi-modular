import { test, expect } from '@playwright/test';

/* The bank's earlier custom dashboards: OpenUI pages composed on the retired credit-risk page (/ecl-risk now redirects
   to the Credit risk module, 8 Nov 2026). They were restored as the bank administrator's own dashboards on the shared
   engine (commit e56459b7, dev_tools/restore_ecl_custom_dashboards.py): one full-width "openui" tile each, at
   /dashboards/mine/{id}, drawn live under that dashboard's filters and period.

   The retired page's "Version history" panel and its "Change this dashboard with AI" box (a prompt that alters or
   removes a part waits for approval) did not move with them: no screen draws them any more. What remains is the stored
   history of the earlier dashboards, checked here through its API. */

type Old = { id: number; name: string; source: string };
type Mine = { id: number; title: string; tiles: { source: string | null }[] };

const restored = async (page: import('@playwright/test').Page) => {
	const res = await page.request.get('/api/packs/custom-dashboards');
	expect(res.status()).toBe(200);
	return ((await res.json()) as { dashboards: Mine[] }).dashboards.filter((d) => d.tiles.some((t) => t.source === 'openui'));
};

test.describe('Custom dashboards (the bank’s earlier OpenUI pages)', () => {
	test('look like the overview: no second title, marker or filter bar', async ({ page }) => {
		const list = await restored(page);
		test.skip(!list.length, 'no restored OpenUI dashboard in this workspace');
		const dash = list[0];
		// the restored tile holds the earlier page's program unchanged
		const old = (await (await page.request.get('/api/ecl-dashboard/custom')).json()) as Old[];
		const before = old.find((d) => d.name === dash.title);
		const now = (await (await page.request.get(`/api/packs/custom-dashboards/${dash.id}`)).json()) as { tiles: { source: string; program?: string }[] };
		if (before) expect(now.tiles.find((t) => t.source === 'openui')?.program).toBe(before.source);

		await page.goto(`/dashboards/mine/${dash.id}`);
		await expect(page.getByRole('heading', { level: 1 })).toHaveText(dash.title);
		const frame = page.locator('[data-view="openui"]').first();
		await expect(frame).toBeVisible({ timeout: 30_000 });
		await expect(frame.getByText('Live data')).toBeHidden();
		await expect(frame.locator('select')).toHaveCount(0); // the page's own filters drive the data
		await expect(frame.getByRole('heading', { level: 2 })).toBeHidden();
	});

	test('keep their version history', async ({ page }) => {
		const list = (await (await page.request.get('/api/ecl-dashboard/custom')).json()) as Old[];
		test.skip(!list.length, 'no earlier custom dashboard in this workspace');
		const v = (await (await page.request.get(`/api/ecl-dashboard/custom/${list[0].id}/versions`)).json()) as {
			versions: { no: number; status: string }[];
		};
		expect(v.versions.length).toBeGreaterThan(0);
		// newest first, and the dashboard as it stands is one applied version
		const nos = v.versions.map((x) => x.no);
		expect(nos).toEqual([...nos].sort((a, b) => b - a));
		expect(v.versions.some((x) => x.status === 'applied')).toBe(true);
	});
});
