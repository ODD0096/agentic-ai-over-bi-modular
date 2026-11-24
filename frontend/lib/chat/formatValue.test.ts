// Spec 1.3 (review finding D5): units come from the column, never a default $; a count is written as a number,
// never as money, whatever is counted — the answer's table agrees with its sentence
// (auto_ontology/server/chat/tests/test_count_columns.py, test_answer_check.py).
import { describe, expect, it } from 'vitest';
import { formatValue } from './formatValue';
import { splitCheck } from './answerCheck';

describe('formatValue', () => {
	it('writes a count as a number', () => {
		for (const column of [
			'invoice_count',
			'invoices',
			'number_of_invoices',
			'n_invoices',
			'loss_count',
			'exposure_count',
		]) {
			expect(formatValue(column, 17)).toBe('17');
			expect(formatValue(column, 1200)).toBe('1,200');
		}
	});
	it('keeps money as money, in the currency the column names', () => {
		expect(formatValue('discount_usd', 12)).toBe('$12.00');
		expect(formatValue('total_amount_usd', 182_265_761.42)).toBe('$182.3M');
		expect(formatValue('credit_limit_aed', 5_000_000)).toBe('AED 5.00M');
	});
	it('invents no currency', () => {
		expect(formatValue('amount_local', 1_250_000)).toBe('1.25M');
		expect(formatValue('invoice_amount', 17)).toBe('17.00');
		expect(formatValue('stage_2_exposure', 1500)).toBe('1.50K');
		expect(formatValue('accounts_balance', 40)).toBe('40.00');
	});
	it('writes a change of a share in percentage points', () => {
		expect(formatValue('stage2_share_change', 0.008)).toBe('+0.8 pp');
		expect(formatValue('coverage_pp', -0.4)).toBe('-0.4 pp');
		expect(formatValue('share_pct', 0.052, 'fraction')).toBe('5.2%');
	});
});

describe('splitCheck', () => {
	it('takes the label block out of the answer', () => {
		const body = JSON.stringify({
			state: 'checked',
			unchecked: [],
			figures: [
				{
					text: '$1.23M',
					metric: 'revenue',
					version: 1,
					source_table: 's.t',
					period: '2026-10',
					unit: 'currency',
				},
			],
		});
		const { text, check } = splitCheck(
			`Revenue was $1.23M.\n\n\`\`\`answer-check\n${body}\n\`\`\``,
		);
		expect(text).toBe('Revenue was $1.23M.');
		expect(check?.state).toBe('checked');
		expect(splitCheck('No label.').check).toBeNull();
	});
});
