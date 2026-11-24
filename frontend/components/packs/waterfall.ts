/* The steps of a budget-to-actual waterfall as the chart prints them (FF-V-04; review VE-P1-02, VE-P1-11): every
   label is the step's own figure, never adjusted. Before, in whole numbers the rounding rest went to the largest step
   (Price 90.6 printed as +92 so the whole numbers reached the end) and a missing step was drawn as 0. Now the labels
   are whole numbers when the whole numbers add up, else one decimal for every label; a missing step is "n/a", drawn
   without a bar, and the bridge says it is incomplete. A step of kind `residual` (FF-V-06, VE-P1-08) is the rest no
   driver measures (the unexplained part): it moves the levels like any step and is drawn apart. */

import type { Row } from './charts';

export type WaterfallBar = {
	label: string;
	/** the step's figure; null when the tile has none (never read as 0) */
	v: number | null;
	kind: string;
	from: number;
	to: number;
};

const num = (v: unknown) =>
	v === null || v === undefined || v === '' || Number.isNaN(Number(v)) ? null : Number(v);

/** A step between the start and the end: a measured driver (`delta`) or the unexplained rest (`residual`). */
export const isStep = (kind: string): boolean => kind === 'delta' || kind === 'residual';

export function waterfallBars(rows: Row[]): WaterfallBar[] {
	return rows.reduce<WaterfallBar[]>((acc, r) => {
		const v = num(r.value);
		const kind = String(r.kind);
		const run = acc[acc.length - 1]?.to ?? 0;
		if (isStep(kind))
			return [...acc, { label: String(r.step), v, kind, from: run, to: run + (v ?? 0) }];
		return [...acc, { label: String(r.step), v, kind, from: 0, to: v ?? run }];
	}, []);
}

/** An axis label on at most two lines, split at a space after at most `width` characters (business review FF-V-06:
 *  the word that says a step is unexplained was the part cut off, and neighbours ran into each other); a second line
 *  longer than 14 characters ends in "…". */
export function axisLines(label: string, width = 11): string[] {
	if (label.length <= width) return [label];
	const cut = label.lastIndexOf(' ', width);
	const first = cut > 0 ? label.slice(0, cut) : label.slice(0, width);
	const rest = label.slice(first.length).trim();
	return [first, rest.length > 14 ? `${rest.slice(0, 13)}…` : rest];
}

/** The steps without a figure (an incomplete bridge). */
export const missingSteps = (bars: WaterfallBar[]): string[] =>
	bars.filter((b) => b.v === null).map((b) => b.label);

/** The decimals every label is printed with (format `number`): 0 when the whole numbers add up from start to end,
 *  else 1. Other formats keep their own. */
export function labelDecimals(bars: WaterfallBar[]): 0 | 1 {
	const ends = bars.filter((b) => !isStep(b.kind));
	const deltas = bars.filter((b) => isStep(b.kind));
	if (ends.length !== 2 || !deltas.length || bars.some((b) => b.v === null)) return 0;
	const sum = deltas.reduce((t, b) => t + Math.round(b.v!), 0);
	return Math.round(ends[0].v!) + sum === Math.round(ends[1].v!) ? 0 : 1;
}
