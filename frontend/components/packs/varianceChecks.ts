/* The four checks of the Variance Investigation (VE-P0-08), graded apart and failing closed: the old single badge
   ("Calculation reconciled") added the drivers back up to the actual, which holds by construction because the unexplained part is
   the remainder, and read a missing value as zero. Each check now says what it compares and turns red when an input
   is missing:
   - source complete: the fields in the filter against those with actual, budget and volume (a field without one drops
     out of the bridge), naming the fields left out;
   - ties to the ledger: the bridge's actual and budget against the ledger and the budget of the same fields, summed
     apart from the bridge; the difference is shown;
   - adds up: budget + price + volume + lifting cost + other = actual, every term present (true by construction when
     nothing is missing, so it only shows when it fails);
   - explanation: what price, volume and lifting cost explain and what is left unexplained; amber when the
     unexplained part is above the organisation's materiality (the module's % of the budget, set in Admin).
   Figures are to one decimal, so a chip foots on its face (business review FF-V-03). */

import type { Row } from './charts';

export type CheckStatus = 'ok' | 'warn' | 'bad';
export type Check = {
	id: 'source' | 'ledger' | 'sum' | 'explained';
	status: CheckStatus;
	text: string;
	/** shown on the chip's hover: what the check compares */
	how: string;
	/** a passing check that holds by construction is not drawn (the arithmetic one) */
	quiet?: boolean;
};

const TOL = 0.05; // USD m: the chips show one decimal
const num = (v: unknown) => (v === null || v === undefined || v === '' ? null : Number(v));

/** The four checks from the tile's rows; `show` formats a USD m figure to one decimal with its sign. */
export function investigationChecks(rows: Row[], show: (v: number) => string): Check[] {
	const bridge = (l: string) =>
		num(rows.find((r) => r.part === 'bridge' && r.label === l)?.value);
	const check = (start: string) =>
		rows.find((r) => r.part === 'check' && String(r.label).startsWith(start));
	const out: Check[] = [];

	const fields = check('Fields with');
	const nY = num(fields?.a);
	const nF = num(fields?.b);
	const leftOut = fields?.kind ? String(fields.kind) : '';
	const howSource =
		'the Upstream fields in the filter against those with an actual, a budget and a planned volume for the month';
	out.push(
		nY === null || nF === null
			? { id: 'source', status: 'bad', text: 'Field coverage not available', how: howSource }
			: nF === 0
				? {
						id: 'source',
						status: 'bad',
						text: 'No Upstream field in the filter',
						how: howSource,
					}
				: nY < nF
					? {
							id: 'source',
							status: 'bad',
							text: `${nY} of ${nF} fields · left out: ${leftOut || 'not named'}`,
							how: howSource,
						}
					: {
							id: 'source',
							status: 'ok',
							text: `${nY} of ${nF} fields complete`,
							how: howSource,
						},
	);

	const ledger = check('Ledger');
	const lA = num(ledger?.a);
	const lB = num(ledger?.b);
	const act = bridge('Actual');
	const bud = bridge('Budget');
	const howLedger =
		'the bridge’s actual and budget against the general ledger and the budget version of the same fields for the closed month, summed apart from the bridge';
	if (lA === null || lB === null || act === null || bud === null)
		out.push({ id: 'ledger', status: 'bad', text: 'Ledger tie not available', how: howLedger });
	else {
		const dA = act - lA;
		const dB = bud - lB;
		out.push(
			Math.abs(dA) < TOL && Math.abs(dB) < TOL
				? {
						id: 'ledger',
						status: 'ok',
						text: 'Ties to GL · difference 0.0 / 0.0',
						how: howLedger,
					}
				: {
						id: 'ledger',
						status: 'bad',
						text: `Off GL · actual ${show(dA)}, budget ${show(dB)}`,
						how: howLedger,
					},
		);
	}

	const terms = ['Budget', 'Price', 'Volume', 'Lifting cost', 'Unexplained', 'Actual'] as const;
	const missing = terms.filter((t) => bridge(t) === null);
	const drivers = ['Price', 'Volume', 'Lifting cost'].reduce((s, d) => s + (bridge(d) ?? 0), 0);
	const other = bridge('Unexplained');
	const howSum =
		'budget + price + volume + lifting cost + other = actual, with every term present';
	if (missing.length)
		out.push({
			id: 'sum',
			status: 'bad',
			text: `Bridge incomplete · ${missing.join(', ').toLowerCase()} missing`,
			how: howSum,
		});
	else {
		const off = bud! + drivers + other! - act!;
		out.push(
			Math.abs(off) < TOL
				? { id: 'sum', status: 'ok', text: 'Bridge adds up', how: howSum, quiet: true }
				: { id: 'sum', status: 'bad', text: `Bridge off by ${show(off)}`, how: howSum },
		);
	}

	const matRow = check('Materiality');
	const mat = num(matRow?.value);
	const matPct = num(matRow?.a);
	const howExpl =
		mat === null
			? 'the part of the gap price, volume and lifting cost do not explain (Unexplained)'
			: `the part of the gap price, volume and lifting cost do not explain (Unexplained), against materiality: ${matPct}% of the budget = ${show(mat).replace(/^\+/, '')} USD m (Admin → module settings)`;
	if (missing.length)
		out.push({
			id: 'explained',
			status: 'bad',
			text: 'Explanation not available',
			how: howExpl,
		});
	else {
		const gap = act! - bud!;
		out.push(
			Math.abs(gap) < TOL
				? { id: 'explained', status: 'ok', text: 'No gap to explain', how: howExpl }
				: mat === null
					? {
							id: 'explained',
							status: 'bad',
							text: `Drivers ${show(drivers)} · unexplained ${show(other!)} · no materiality`,
							how: howExpl,
						}
					: Math.abs(other!) > mat
						? {
								id: 'explained',
								status: 'warn',
								text: `Unexplained ${show(other!)} of the ${show(gap)} gap · above materiality`,
								how: howExpl,
							}
						: {
								id: 'explained',
								status: 'ok',
								text: `Drivers ${show(drivers)} · unexplained ${show(other!)}`,
								how: howExpl,
							},
		);
	}
	return out;
}
