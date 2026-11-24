import { describe, expect, it } from 'vitest';
import { parseChartSpec } from './parse';

// The Chief of Staff's Brent chart (19 Nov 2026) named the colour "orange": the whole chart was rejected and the
// person saw its JSON. A colour outside the palette now falls back to the default colour.
const brent = (color: string) =>
	JSON.stringify({
		type: 'line',
		title: 'Brent observed vs price deck (USD/bbl)',
		x: { key: 'period' },
		series: [
			{ key: 'brent', label: 'Brent observed', color: 'blue' },
			{ key: 'deck', label: 'Price deck Brent', color },
		],
		data: [
			{ period: '2026-09', brent: 84.49, deck: 78.0 },
			{ period: '2026-10', brent: 83.8, deck: 78.0 },
		],
	});

describe('parseChartSpec', () => {
	it('draws a chart whose series names a colour outside the palette', () => {
		const spec = parseChartSpec(brent('orange'));
		expect(spec).not.toBeNull();
		expect(spec?.series.map((s) => s.color)).toEqual(['blue', undefined]);
	});

	it('keeps a colour from the palette', () => {
		expect(parseChartSpec(brent('amber'))?.series[1].color).toBe('amber');
	});
});

describe('the y axis of a line', () => {
	it('fits values that sit close together, and keeps 0 for bars', async () => {
		const { computeDomain } = await import('./scale');
		const ebitda = [1504, 1530, 1491, 1550, 1482];
		const line = computeDomain(ebitda, false, true);
		expect(line.min).toBeGreaterThan(1000);
		expect(line.min).toBeLessThanOrEqual(1482);
		expect(line.max).toBeGreaterThanOrEqual(1550);
		expect(computeDomain(ebitda).min).toBe(0);
		expect(computeDomain([5, 80], false, true).min).toBe(0); // a wide spread keeps 0
	});
});
