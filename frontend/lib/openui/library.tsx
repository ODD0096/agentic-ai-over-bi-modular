/* The ECL Narrator OpenUI catalogue: one definition for two uses.

   - The browser builds the library with the real renderers (components/openui/renderers.tsx).
   - The server builds it with empty renderers and asks it for the system prompt
     (library.prompt), so what the model is told is exactly what the renderer draws.

   Pages hold no figures. Data comes from Query("ecl_dataset" | "answer", …), and every
   figure is a pluck of a query column (data.rows.ecl) or an @builtin over one (@Sum,
   @First, @Sort, @Filter). The server refuses a program with a typed number. */

import type { FC } from 'react';
import type { ComponentRenderProps } from '@openuidev/react-lang';
import { z } from 'zod';

/** The OpenUI functions that build a library: react-lang in the browser, lang-core on the server
    (route handlers run without React's client APIs, which react-lang needs when it loads). */
export type Kit = {
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	defineComponent: (config: any) => any;
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	createLibrary: (def: any) => any;
	reactive: <T extends z.ZodType>(schema: T) => T;
};

export const FORMATS = ['money', 'percent', 'number', 'text', 'date'] as const;
const Format = z.enum(FORMATS).optional().describe('money = USD amounts, percent = shares stored as 0-1, number = counts');
const Drill = z
	.string()
	.optional()
	.describe('Follow-up question asked in the chat when the reader clicks an item; {label} is replaced by the item, e.g. "Break down {label} ECL by sector"');

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type R = FC<ComponentRenderProps<any>>;
export type Renderers = Record<
	| 'Page'
	| 'Section'
	| 'Tabs'
	| 'Tab'
	| 'FilterBar'
	| 'Filter'
	| 'Option'
	| 'Kpis'
	| 'Kpi'
	| 'Series'
	| 'Bars'
	| 'Line'
	| 'Donut'
	| 'Column'
	| 'Table'
	| 'Callout',
	R
>;

export function buildLibrary(r: Renderers, kit: Kit) {
	const { defineComponent, createLibrary, reactive } = kit;
	const Option = defineComponent({
		name: 'Option',
		description: 'One choice of a Filter.',
		props: z.object({ value: z.string(), label: z.string() }),
		component: r.Option,
	});
	const Filter = defineComponent({
		name: 'Filter',
		description: 'A dropdown bound to a $variable; pass the variable in the Query args so the page re-fetches.',
		props: z.object({
			label: z.string(),
			name: z.string(),
			options: z.array(Option.ref),
			value: reactive(z.string()).optional(),
		}),
		component: r.Filter,
	});
	const FilterBar = defineComponent({
		name: 'FilterBar',
		description: 'A row of filters at the top of a page.',
		props: z.object({ filters: z.array(Filter.ref) }),
		component: r.FilterBar,
	});
	const Kpi = defineComponent({
		name: 'Kpi',
		description: 'One headline figure, with an optional change against the start of the period.',
		props: z.object({
			label: z.string(),
			value: z.union([z.number(), z.string()]).nullable().describe('a number, or a name such as the top sector'),
			format: Format,
			delta: z.number().nullable().optional().describe('change in the same unit, e.g. @Sum(d.rows.ecl) - @Sum(d.rows.ecl_base)'),
			deltaLabel: z.string().optional(),
			lowerIsBetter: z.boolean().optional().describe('true for risk figures such as ECL, so a rise shows as unfavourable'),
		}),
		component: r.Kpi,
	});
	const Kpis = defineComponent({
		name: 'Kpis',
		description: 'A row of headline figures.',
		props: z.object({ items: z.array(Kpi.ref) }),
		component: r.Kpis,
	});
	const Series = defineComponent({
		name: 'Series',
		description: 'One named series of numbers for Bars or Line.',
		props: z.object({ label: z.string(), values: z.array(z.number().nullable()) }),
		component: r.Series,
	});
	const Bars = defineComponent({
		name: 'Bars',
		description: 'Bars per category; horizontal for rankings and long labels.',
		props: z.object({
			title: z.string(),
			labels: z.array(z.string()),
			series: z.array(Series.ref),
			format: Format,
			orientation: z.enum(['horizontal', 'vertical']).optional(),
			drill: Drill,
		}),
		component: r.Bars,
	});
	const Line = defineComponent({
		name: 'Line',
		description: 'A trend over months.',
		props: z.object({ title: z.string(), x: z.array(z.string()), series: z.array(Series.ref), format: Format }),
		component: r.Line,
	});
	const Donut = defineComponent({
		name: 'Donut',
		description: 'Parts of one whole.',
		props: z.object({
			title: z.string(),
			labels: z.array(z.string()),
			values: z.array(z.number().nullable()),
			format: Format,
			drill: Drill,
		}),
		component: r.Donut,
	});
	const Column = defineComponent({
		name: 'Column',
		description: 'One column of a Table.',
		props: z.object({ field: z.string(), label: z.string(), format: Format }),
		component: r.Column,
	});
	const Table = defineComponent({
		name: 'Table',
		description: 'Rows to scan; the first column names the row.',
		props: z.object({
			title: z.string(),
			rows: z.array(z.record(z.string(), z.unknown())),
			columns: z.array(Column.ref),
			drill: Drill,
		}),
		component: r.Table,
	});
	const Callout = defineComponent({
		name: 'Callout',
		description: 'One short sentence of context in words only (no figures).',
		props: z.object({ title: z.string(), text: z.string(), tone: z.enum(['info', 'warning', 'critical']).optional() }),
		component: r.Callout,
	});
	const Leaf = z.union([Kpis.ref, Bars.ref, Line.ref, Donut.ref, Table.ref, Callout.ref, FilterBar.ref]);
	const Section = defineComponent({
		name: 'Section',
		description: 'A titled group of components laid out side by side.',
		props: z.object({ title: z.string(), children: z.array(Leaf) }),
		component: r.Section,
	});
	const Tab = defineComponent({
		name: 'Tab',
		description: 'One tab of Tabs.',
		props: z.object({ label: z.string(), children: z.array(z.union([Leaf, Section.ref])) }),
		component: r.Tab,
	});
	const Tabs = defineComponent({
		name: 'Tabs',
		description: 'Tabs to split a larger page into views.',
		props: z.object({ tabs: z.array(Tab.ref) }),
		component: r.Tabs,
	});
	const Page = defineComponent({
		name: 'Page',
		description: 'The page: a title and its components in reading order.',
		props: z.object({ title: z.string(), children: z.array(z.union([Leaf, Section.ref, Tabs.ref])) }),
		component: r.Page,
	});
	return createLibrary({
		components: [Page, Section, Tabs, Tab, FilterBar, Filter, Option, Kpis, Kpi, Series, Bars, Line, Donut, Table, Column, Callout],
		root: 'Page',
	});
}

export const COMPONENT_NAMES = [
	'Page',
	'Section',
	'Tabs',
	'Tab',
	'FilterBar',
	'Filter',
	'Option',
	'Kpis',
	'Kpi',
	'Series',
	'Bars',
	'Line',
	'Donut',
	'Table',
	'Column',
	'Callout',
];

export const RULES = [
	'There are NO numeric literals anywhere in the program. Every figure is a column of a Query result (d.rows.ecl) or an @builtin over one (@Sum, @First, @Last, @Sort, @Filter, @Count, @Avg, @Max, @Min). Never type a number, never copy a figure from the data. The only exception: the value compared in @Filter may be a category number, e.g. @Filter(d.rows, "stage", "==", 3).',
	'Declare the host filters first: $region = null, $product = null, $period = null (the host fills them). Never add a FilterBar: the dashboard page has its own filters for region, product and period.',
	'Titles, labels and callouts carry words only. Names such as "Stage 3" or "IFRS 9" are fine.',
	'Use format "money" for USD amounts (ECL, exposure, balances), "percent" for shares (stored as 0 to 1), "number" for counts.',
	'Mark risk figures (ECL, stage 3, migrations) with lowerIsBetter true on Kpi.',
	'Give charts of a category a drill question, e.g. drill "Break down {label} ECL by sector", so the reader can click through to the chat.',
	'Use Tabs when the page has more than four components. Use Section to place related charts side by side.',
	'Do not use Mutation, Action, Button or @Set/@Reset/@Run: pages only read.',
	'Write root = Page(...) first, then the Query statements, then the components, so the page streams in top-down.',
];

export function dashboardPromptOptions(datasets: Record<string, string[]>) {
	const list = Object.entries(datasets)
		.map(([n, cols]) => `${n}: ${cols.join(', ')}`)
		.join('; ');
	return {
		preamble:
			'You compose a dashboard of an IFRS 9 expected credit loss (ECL) portfolio for a bank executive, in OpenUI Lang. Make it insightful and beautiful: lead with the key figures and their change, then the charts that explain them.',
		tools: [
			{
				name: 'ecl_dataset',
				description: `Rows of one ECL dataset for the current filters, as {rows: [...]}. Datasets and their columns: ${list}. *_base columns hold the value at the start of the period, *_change the change. The host sets $region, $product and $period from its own filter bar: ALWAYS pass {name: "<dataset>", region: $region, product: $product, period: $period}, and do not add filters for these three.`,
				outputSchema: { type: 'object', properties: { rows: { type: 'array', items: { type: 'object' } } } },
				inputSchema: {
					type: 'object',
					properties: {
						name: { type: 'string', enum: Object.keys(datasets) },
						region: { type: 'string' },
						product: { type: 'string' },
						period: { type: 'string' },
					},
					required: ['name'],
				},
			},
		],
		toolExamples: [
			'root = Page("Concentration", [k, s])\nc = Query("ecl_dataset", {name: "countries", region: $region, product: $product, period: $period}, {rows: []})\nkp = Query("ecl_dataset", {name: "kpis", region: $region, product: $product, period: $period}, {rows: []})\nk = Kpis([Kpi("ECL", @First(kp.rows).ecl, "money", @First(kp.rows).ecl_movement, "in the period", true)])\ns = Section("Where the ECL sits", [b])\nb = Bars("ECL by country", c.rows.country, [Series("ECL", c.rows.ecl), Series("At start", c.rows.ecl_base)], "money", "horizontal", "Break down {label} ECL by sector")',
		],
		additionalRules: RULES,
	};
}

export function answerPromptOptions(columns: string[], sample: unknown) {
	return {
		preamble:
			'You compose ONE compact answer card (not a dashboard) for a question a bank executive asked about their ECL data, in OpenUI Lang. The card sits inside a chat, under the agent\'s text answer. Pick the single visual that fits the shape of the data best, so different questions get different cards.',
		tools: [
			{
				name: 'answer',
				description: `The rows that answer the question, as {rows: [...]}. Columns: ${columns.join(', ')}. First row: ${JSON.stringify(sample)}. Call it with {}.`,
				inputSchema: { type: 'object', properties: {} },
				outputSchema: { type: 'object', properties: { rows: { type: 'array', items: { type: 'object' } } } },
			},
		],
		toolExamples: [
			'root = Page("ECL mix by segment", [d])\na = Query("answer", {}, {rows: []})\nd = Donut("Share of ECL by segment", a.rows.segment, a.rows.total_ecl, "money", "Break down {label} ECL by product")',
			'root = Page("Exposure by region", [b])\na = Query("answer", {}, {rows: []})\nb = Bars("Exposure by region", a.rows.region_name, [Series("Exposure", a.rows.total_exposure)], "money", "horizontal", "Break down {label} exposure by country")',
			'root = Page("ECL over the year", [k, l])\na = Query("answer", {}, {rows: []})\nk = Kpis([Kpi("Latest ECL", @Last(a.rows).total_ecl, "money", @Last(a.rows).total_ecl - @First(a.rows).total_ecl, "since the first month", true)])\nl = Line("ECL by month", a.rows.snapshot_date, [Series("ECL", a.rows.total_ecl)], "money")',
		],
		additionalRules: [
			...RULES.filter((r) => !r.startsWith('Use Tabs')),
			'Use at most TWO components: optionally one Kpis row with at most two Kpi (only when a total, a change or the top item adds something the visual does not show), then ONE visual.',
			'Choose the visual by the data: a month or date column -> Line; parts of one whole with up to eight categories (a mix, a split, a breakdown by segment or stage) -> Donut; a ranking or more categories -> horizontal Bars; two measures per category (start and end, two dates, two stages) -> Bars with two Series; many columns or a list of accounts -> Table only.',
			'Never add a Table when the visual already shows every row. No Section, Tabs, FilterBar or Callout in an answer card.',
			'Never put measures of different units on one axis. When each row is a different metric (a metric or name column with a value column: an amount, a count and a ratio), there is nothing to chart: show them as Kpis, each with its own format (money for USD amounts, percent for ratios and coverage, number for counts), at most four, and no other visual.',
			'Give every Bars, Line and Donut the format of its measure: money for USD amounts, percent for shares and ratios, number for counts.',
			'A Kpi value is a number from the data, or a name from the data such as the top item (@First(@Sort(a.rows, "x", "desc")).name).',
			'Keep the Page title short (a few words); it must not repeat the question.',
		],
	};
}
