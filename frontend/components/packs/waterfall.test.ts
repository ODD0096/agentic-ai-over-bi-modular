import { describe, expect, it } from 'vitest';

import type { Row } from './charts';
import { axisLines, isStep, labelDecimals, missingSteps, waterfallBars } from './waterfall';

// the Corvane Upstream bridge, October 2026 (the investigation tile's rows)
const upstream: Row[] = [
	{ step: 'Budget', value: 1252.4727, kind: 'start' },
	{ step: 'Price', value: 90.6472, kind: 'delta' },
	{ step: 'Volume', value: -16.0251, kind: 'delta' },
	{ step: 'Lifting cost', value: -54.5329, kind: 'delta' },
	{ step: 'Unexplained', value: -0.6612, kind: 'residual' },
	{ step: 'Actual', value: 1271.9007, kind: 'end' },
];

describe('waterfall labels (VE-P1-11)', () => {
	it('keeps every step its own figure: Price stays 90.6, never the rounding rest of +92', () => {
		const bars = waterfallBars(upstream);
		expect(bars.find((b) => b.label === 'Price')!.v).toBeCloseTo(90.6472);
		// in whole numbers 1,252 + 91 − 16 − 55 − 1 = 1,271, not 1,272: every label goes to one decimal instead
		expect(labelDecimals(bars)).toBe(1);
	});

	it('stays in whole numbers when the whole numbers add up', () => {
		const rows: Row[] = [
			{ step: 'Budget', value: 1471, kind: 'start' },
			{ step: 'Revenue', value: 79.2, kind: 'delta' },
			{ step: 'Operating cost', value: -65.1, kind: 'delta' },
			{ step: 'Actual', value: 1485.1, kind: 'end' },
		];
		expect(labelDecimals(waterfallBars(rows))).toBe(0);
	});
});

describe('waterfall missing steps (VE-P1-02)', () => {
	it('keeps a missing step missing (null), never 0, and names it', () => {
		const rows: Row[] = upstream.map((r) => (r.step === 'Volume' ? { ...r, value: null } : r));
		const bars = waterfallBars(rows);
		expect(bars.find((b) => b.label === 'Volume')!.v).toBeNull();
		expect(missingSteps(bars)).toEqual(['Volume']);
		expect(labelDecimals(bars)).toBe(0); // nothing to foot: the bridge is incomplete
	});

	it('runs the levels through the steps that are present', () => {
		const bars = waterfallBars(upstream);
		const other = bars.find((b) => b.label === 'Unexplained')!;
		expect(other.from).toBeCloseTo(1252.4727 + 90.6472 - 16.0251 - 54.5329);
		expect(missingSteps(bars)).toEqual([]);
	});
});

describe('waterfall residual (VE-P1-08)', () => {
	it('moves the levels like a driver and is named apart', () => {
		const bars = waterfallBars(upstream);
		const rest = bars.find((b) => b.label === 'Unexplained')!;
		expect(isStep(rest.kind) && rest.kind === 'residual').toBe(true);
		expect(rest.to).toBeCloseTo(1271.9007);
	});
});

describe('axis labels (business review FF-V-06)', () => {
	it('keeps the qualifier on a second line instead of cutting it off', () => {
		expect(axisLines('Volume')).toEqual(['Volume']);
		expect(axisLines('Other Opex (unexplained)')).toEqual(['Other Opex', '(unexplained)']);
		expect(axisLines('Price and margin')).toEqual(['Price and', 'margin']);
		expect(axisLines('Cost inflation')).toEqual(['Cost', 'inflation']);
	});
});
