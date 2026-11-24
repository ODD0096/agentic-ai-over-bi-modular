import { describe, expect, it } from 'vitest';
import type { Row } from './charts';
import { missingLines, missingText, otherLast, rowsForComparison } from './varianceTree';

const rows: Row[] = [
	{ id: 'e', value: -2, vs_budget: -2, vs_forecast: null, miss_vs_forecast: 2 },
	{
		id: 'a1',
		value: 10,
		vs_budget: 10,
		vs_forecast: 5,
		show_vs_budget: true,
		show_vs_forecast: true,
	},
	{
		id: 'a2',
		value: 0,
		vs_budget: 0,
		vs_forecast: 10,
		show_vs_budget: false,
		show_vs_forecast: true,
	},
	{ id: 'v', value: -11.7, vs_budget: -11.7, vs_forecast: null },
];

describe('rowsForComparison', () => {
	it('never shows another comparison for a missing one (VE-P0-03, VE-P0-07)', () => {
		const out = rowsForComparison(rows, 'vs_forecast');
		expect(out.find((r) => r.id === 'v')?.value).toBeNull();
		expect(out.find((r) => r.id === 'e')?.value).toBeNull();
	});
	it("keeps each comparison's own largest accounts (VE-P0-04)", () => {
		expect(rowsForComparison(rows, 'vs_budget').map((r) => r.id)).toEqual(['e', 'a1', 'v']);
		expect(rowsForComparison(rows, 'vs_forecast').map((r) => r.id)).toEqual([
			'e',
			'a1',
			'a2',
			'v',
		]);
	});
	it('leaves rows alone without comparisons', () => {
		expect(rowsForComparison(rows, 'value')).toBe(rows);
	});
	it('counts the missing lines of a node', () => {
		expect(missingLines(rows[0]!, 'vs_forecast')).toBe(2);
		expect(missingLines(rows[1]!, 'vs_forecast')).toBe(0);
	});
});

describe('missingText', () => {
	it('says what is missing instead of a figure', () => {
		expect(
			missingText({ id: 'v', miss_vs_forecast: 1, n_lines: 1 }, 'vs_forecast', 'vs Forecast'),
		).toBe('No forecast');
		expect(
			missingText({ id: 'e', miss_vs_forecast: 2, n_lines: 8 }, 'vs_forecast', 'vs Forecast'),
		).toBe('Partial · 6 of 8 lines');
		expect(missingText({ id: 'p' }, 'vs_prior', 'vs Prior year')).toBe('No prior year');
	});
});

describe('otherLast', () => {
	it('puts Other accounts after the accounts', () => {
		const out = otherLast([
			{ id: 'EBITDA|o:CC:b' },
			{ id: 'EBITDA|a:CC:4000' },
			{ id: 'EBITDA|a:CC:5100' },
		]);
		expect(out.map((r) => r.id)).toEqual([
			'EBITDA|a:CC:4000',
			'EBITDA|a:CC:5100',
			'EBITDA|o:CC:b',
		]);
	});
});
