/* The variance tree's rows under one comparison (VE-P0-03, VE-P0-04, VE-P0-07): the value is the chosen comparison's
   and nothing else — a missing comparison stays missing (null, shown as "n/a" with the number of lines missing), never
   another comparison's figure; a GL account or "Other accounts" row the tile marks as not shown under that comparison
   (show_<comparison> = false) is left out, so every node lists that comparison's own largest accounts and adds up. */

import type { Row } from './charts';

/** The rows to draw under comparison `cmp` (a row key such as vs_budget); without comparisons (`value`) unchanged. */
export const rowsForComparison = (rows: Row[], cmp: string): Row[] =>
	cmp === 'value'
		? rows
		: rows
				.filter((r) => r[`show_${cmp}`] !== false)
				.map((r) => ({ ...r, value: r[cmp] ?? null }));

/** How many lines of a node have no row for the comparison (0 when complete or unknown). */
export const missingLines = (r: Row, cmp: string): number => Number(r[`miss_${cmp}`] ?? 0) || 0;

/** The text of a missing comparison (business review FF-V-02): "No forecast" when every line lacks it, "Partial · 6 of 8
 *  lines" when only some do — never a figure. */
export const missingText = (r: Row, cmp: string, cmpLabel: string): string => {
	const total = Number(r.n_lines ?? 0) || 0;
	const miss = missingLines(r, cmp);
	if (total > 0 && miss > 0 && miss < total) return `Partial · ${total - miss} of ${total} lines`;
	return `No ${cmpLabel.replace(/^vs /i, '').toLowerCase()}`;
};

/** "Other accounts" rows (id `…|o:…`) go after the accounts they complete. */
export const isOther = (r: Row): boolean => String(r.id ?? '').includes('|o:');
export const otherLast = (list: Row[]): Row[] => [
	...list.filter((r) => !isOther(r)),
	...list.filter(isOther),
];
