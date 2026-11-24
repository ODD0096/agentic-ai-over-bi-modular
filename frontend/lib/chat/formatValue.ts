/* A query result's values as a person reads them, judged by the column name: money in its own currency ($182.3M,
   AED 5.00M, or the figure alone when the column names no currency), shares as 5.2%, changes of a share in pp, dates
   as 30 Nov 2026, counts with separators. The same rules as the answer the agent writes
   (auto_ontology/retrieval/text_to_sql/answer_from_rows.py, spec 1.3), so the table and the sentence agree. A count
   is never money ("invoice_count" is 17, not $17.00), and no currency is ever assumed. */

const MONEY =
	/usd|amount|balance|ecl|exposure|outstanding|\bead\b|loss|provision|value|aed|sar|limit|revenue|cost|opex|capex|spend|ebitda|invoice/i;
const SHARE = /ratio|rate|share|pct|percent|coverage|\bpd\b|_pd\b|^pd$|lgd|prob/i;
const COUNT_WORD = /\b(count|counts|number|num|nr|cnt|n)\b/i;
const COUNT =
	/count|^n$| n$|accounts|number|stage|days|dpd|customers|loans|invoices|cargoes|wells|orders|events|tickets|injuries|transactions/i;
const CHANGE = /\b(change|delta|diff|difference|movement|var|variance)\b/i;
const PP = /\b(pp|ppt|pct points?|percentage points?)\b/i;
const CODE = /\b(usd|aed|sar|omr|qar|kwd|bhd|egp|eur|gbp|jpy|chf)\b/i;
const DATE = /^\d{4}-\d{2}-\d{2}/;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const money = (x: number, currency: string | null) => {
	const a = Math.abs(x);
	const sign = x < 0 ? '−' : '';
	const sym = currency === 'USD' ? '$' : currency ? `${currency} ` : '';
	for (const [div, unit] of [
		[1e9, 'B'],
		[1e6, 'M'],
		[1e3, 'K'],
	] as const) {
		if (a >= div) {
			const n = a / div;
			return `${sign}${sym}${n < 10 ? n.toFixed(2) : n.toLocaleString('en-US', { maximumFractionDigits: 1, minimumFractionDigits: 1 })}${unit}`;
		}
	}
	return `${sign}${sym}${a.toLocaleString('en-US', { maximumFractionDigits: 2, minimumFractionDigits: 2 })}`;
};

/** How a share column is stored, judged on the whole column (never per value: -1.1 and -3.9 in one column are both
    percentages): 'fraction' when every number is within ±1.5, 'percent' when any is larger. */
export function shareScale(values: unknown[]): 'fraction' | 'percent' | undefined {
	const nums = values
		.filter((v) => v != null && v !== '' && typeof v !== 'boolean')
		.map((v) => Math.abs(Number(v)))
		.filter((n) => !isNaN(n));
	if (nums.length === 0) return undefined;
	return Math.max(...nums) <= 1.5 ? 'fraction' : 'percent';
}

/** True when the column holds shares (5.2%) by its name. */
export const isShareColumn = (column: string) =>
	SHARE.test(column.replace(/_/g, ' ').toLowerCase());

export function formatValue(column: string, raw: unknown, scale?: 'fraction' | 'percent'): string {
	if (raw == null || raw === '') return '—';
	if (typeof raw === 'boolean') return raw ? 'yes' : 'no';
	const s = String(raw);
	if (DATE.test(s)) {
		const [y, m, d] = [Number(s.slice(0, 4)), Number(s.slice(5, 7)), Number(s.slice(8, 10))];
		return `${d} ${MONTHS[m - 1]} ${y}`;
	}
	const x =
		typeof raw === 'number' ? raw : s.trim() !== '' && !isNaN(Number(s)) ? Number(s) : null;
	if (x == null) return s;
	const name = column.replace(/_/g, ' ').toLowerCase(); // exposure_weighted_pd_12m -> words, so \bpd\b matches
	const code = CODE.exec(name);
	const pp =
		PP.test(name) || (SHARE.test(name) && CHANGE.test(name) && !/\b(pct|percent)\b/.test(name));
	if (pp || SHARE.test(name)) {
		// a column that says pp holds percentage points already
		const asFraction = PP.test(name)
			? false
			: scale
				? scale === 'fraction'
				: Math.abs(x) <= 1.5;
		const n = asFraction ? x * 100 : x;
		return pp ? `${n >= 0 ? '+' : ''}${n.toFixed(1)} pp` : `${n.toFixed(1)}%`;
	}
	const count =
		(COUNT_WORD.test(name) && !/\b(amount|value|usd)\b/.test(name)) ||
		(COUNT.test(name) && !MONEY.test(name.replace('account', '').replace('invoices', '')));
	if (count) return Number.isInteger(x) ? x.toLocaleString('en-US') : x.toFixed(1);
	if (MONEY.test(name) || code)
		return money(x, code && !name.includes('local') ? code[1].toUpperCase() : null);
	return Number.isInteger(x)
		? x.toLocaleString('en-US')
		: x.toLocaleString('en-US', { maximumFractionDigits: 2 });
}

/** total_outstanding_balance_usd -> Total outstanding balance (USD) */
export function columnLabel(column: string): string {
	let words = column.replace(/_/g, ' ').trim();
	let unit = '';
	if (/ usd$/i.test(words)) {
		words = words.slice(0, -4);
		unit = ' (USD)';
	}
	words = words
		.replace(/\b(ecl|ead|pd|lgd|dpd|ifrs|id|gcc)\b/gi, (m) => m.toUpperCase())
		.replace(/\bstage(\d)/gi, 'stage $1');
	return words.charAt(0).toUpperCase() + words.slice(1) + unit;
}

/** True for a value that reads as a figure (right-aligned, tabular). */
export const isFigure = (raw: unknown) =>
	typeof raw === 'number' ||
	(typeof raw === 'string' && raw.trim() !== '' && !isNaN(Number(raw)) && !DATE.test(raw));
