import { test, expect, type Page, type Locator } from '@playwright/test';
import { noHorizontalScroll, watchErrors } from './helpers';

/* Visual baselines of the shell and the main surfaces (ADR-0003): All Dashboards, the ECL narrator dashboard and
   Admin → Overview, each with the top bar and the nav rail, at the three viewports of the design pipeline. The
   baseline guards layout, look and chrome. Live content is made transparent, not covered: each surface names its
   figures, counts and chart bodies, which keep their place but are not drawn, and the Work badge is hidden; so the
   layout and every fixed label are still compared while new data is not a visual change. The functional specs check
   the content. The theme is fixed to light, so it does not follow the organisation's brand. */

const SIZES = [['1440x900', 1440, 900], ['1280x760', 1280, 760], ['390x844', 390, 844]] as const;

/** live: figures and counts (text only); charts: chart bodies (text and graphics); counted: elements hidden only when
    their text holds a digit (a sentence with a count in it). */
type Surface = { name: string; route: string; ready: (p: Page) => Locator; live: string; charts?: string; counted?: string };

const SURFACES: Surface[] = [
	{
		name: 'all-dashboards',
		route: '/dashboards',
		ready: (p) => p.getByRole('heading', { name: /all dashboards/i }),
		live: '[class*="__miniValue"]',
	},
	{
		name: 'ecl-dashboard',
		route: '/dashboards/credit-risk',
		ready: (p) => p.locator('[class*="__kpiVal"]').first(),
		live: '[class*="__kpiVal"], [class*="__kpiSub"], [aria-label="Compared period"]',
		charts: '[class*="__cardBody"]',
	},
	{
		name: 'admin-overview',
		route: '/admin',
		ready: (p) => p.getByRole('heading', { name: 'Overview' }),
		live: '[class*="__stat"] b, [class*="__stat"] small, [class*="__num"]',
		charts: '[class*="__bar"]',
		counted: 'main li span',
	},
];

const BADGES = '.ff-nav-badge, nav[aria-label="Main"] .absolute.rounded-full';

/** A selector list and everything inside its elements. */
const within = (sel: string) => sel.split(', ').flatMap((x) => [x, `${x} *`]).join(', ');
const NO_TEXT = 'color: transparent !important; -webkit-text-fill-color: transparent !important;';
const NO_GRAPHICS = 'background: transparent !important; fill: transparent !important; stroke: transparent !important; border-color: transparent !important; box-shadow: none !important;';

async function hideLive(page: Page, s: Surface) {
	if (s.counted)
		await page.locator(s.counted).evaluateAll((els) =>
			els.filter((e) => /\d/.test(e.textContent ?? '')).forEach((e) => e.setAttribute('data-visual-live', '')),
		);
	const css = [
		`${within(`${s.live}, [data-visual-live]`)} { ${NO_TEXT} }`,
		`${BADGES} { visibility: hidden !important; }`,
		s.charts ? `${within(s.charts)} { ${NO_TEXT} ${NO_GRAPHICS} }` : '',
	];
	await page.addStyleTag({ content: css.join('\n') });
}

for (const s of SURFACES) {
	test(`visual: ${s.name}`, async ({ page, baseURL }) => {
		const errors = watchErrors(page);
		await page.context().addCookies([{ name: 'ff_theme', value: 'light', url: baseURL! }]);
		for (const [size, w, h] of SIZES) {
			await page.setViewportSize({ width: w, height: h });
			await page.goto(s.route);
			await expect(s.ready(page)).toBeVisible();
			await page.waitForLoadState('networkidle');
			await page.evaluate(() => document.fonts.ready);
			await page.mouse.move(0, 0);
			await noHorizontalScroll(page);
			await hideLive(page, s);
			await expect(page).toHaveScreenshot(`${s.name}-${size}.png`);
		}
		expect(errors).toEqual([]);
	});
}
