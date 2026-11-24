import { describe, expect, it } from 'vitest';

import type { Row } from './charts';
// one case set for the screen and the variance contract (FF-V-04): the Python side reads the same file
import cases from './varianceChecks.cases.json';
import { investigationChecks } from './varianceChecks';

const show = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(1)}`;

const bridge = (b: Record<string, number | null>): Row[] =>
	Object.entries(b).map(([label, value]) => ({ part: 'bridge', label, value }));
const complete = (over: Record<string, number | null> = {}): Row[] => [
	...bridge({
		Budget: 100,
		Price: 3,
		Volume: 2,
		'Lifting cost': -1,
		Unexplained: 1,
		Actual: 105,
		...over,
	}),
	{ part: 'check', label: 'Fields with actual, budget and volume', a: 4, b: 4, kind: null },
	{ part: 'check', label: 'Ledger · Upstream fields · EBITDA · USD m', a: 105, b: 100 },
	{ part: 'check', label: 'Materiality · USD m', value: 5, a: 5 },
];
const all = (rows: Row[]) => investigationChecks(rows, show);
const status = (rows: Row[]) => Object.fromEntries(all(rows).map((c) => [c.id, c.status]));
const text = (rows: Row[], id: string) => all(rows).find((c) => c.id === id)!.text;

describe('investigationChecks (VE-P0-08)', () => {
	it('passes all four on a complete bridge that ties to the ledger; the arithmetic one stays quiet', () => {
		const rows = complete();
		expect(status(rows)).toEqual({ source: 'ok', ledger: 'ok', sum: 'ok', explained: 'ok' });
		expect(all(rows).find((c) => c.id === 'sum')!.quiet).toBe(true);
		expect(text(rows, 'source')).toBe('4 of 4 fields complete');
		expect(text(rows, 'ledger')).toBe('Ties to GL · difference 0.0 / 0.0');
		expect(text(rows, 'explained')).toBe('Drivers +4.0 · unexplained +1.0');
	});

	it('fails source and ledger when a field dropped out, naming it, though the bridge still adds up', () => {
		const rows = complete().map((r) =>
			r.label === 'Fields with actual, budget and volume'
				? { ...r, a: 3, kind: 'Brask field' }
				: String(r.label).startsWith('Ledger')
					? { ...r, a: 112, b: 104 }
					: r,
		);
		expect(status(rows)).toEqual({ source: 'bad', ledger: 'bad', sum: 'ok', explained: 'ok' });
		expect(text(rows, 'source')).toBe('3 of 4 fields · left out: Brask field');
		expect(text(rows, 'ledger')).toBe('Off GL · actual −7.0, budget −4.0');
	});

	it('fails closed on a missing driver instead of reading it as zero', () => {
		const rows = complete({ Volume: null });
		expect(status(rows)).toMatchObject({ sum: 'bad', explained: 'bad' });
		expect(all(rows).find((c) => c.id === 'sum')!.quiet).toBeUndefined();
		expect(text(rows, 'sum')).toBe('Bridge incomplete · volume missing');
	});

	it('fails every check when the coverage, ledger and materiality rows are absent', () => {
		expect(status(bridge({ Budget: 100, Actual: 105 }))).toEqual({
			source: 'bad',
			ledger: 'bad',
			sum: 'bad',
			explained: 'bad',
		});
	});

	it('flags an unexplained remainder above materiality', () => {
		const rows = complete({ Price: 1, Volume: -2, 'Lifting cost': 0, Unexplained: 6 });
		const c = all(rows).find((x) => x.id === 'explained')!;
		expect(c.status).toBe('warn');
		expect(c.text).toBe('Unexplained +6.0 of the +5.0 gap · above materiality');
		expect(c.how).toContain('5% of the budget = 5.0 USD m');
	});

	it('says there is no gap to explain when actual equals budget', () => {
		const rows = complete({
			Price: 0,
			Volume: 0,
			'Lifting cost': 0,
			Unexplained: 0,
			Actual: 100,
		}).map((r) => (String(r.label).startsWith('Ledger') ? { ...r, a: 100 } : r));
		expect(text(rows, 'explained')).toBe('No gap to explain');
	});
});

describe('investigationChecks · the shared case set', () => {
	for (const c of cases.cases)
		it(c.name, () => {
			const got = Object.fromEntries(
				investigationChecks(c.rows as unknown as Row[], show).map((x) => [
					x.id,
					[x.status, x.text],
				]),
			);
			for (const [id, want] of Object.entries(c.want)) expect(got[id]).toEqual(want);
		});
});
