/* How a saved answer's values read in a page: amounts compact ($162.9M), shares as %, counts plain,
   dates as 30 Nov 2026, stage numbers as Stage 2. */

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const human = (c: string) =>
	c
		.replace(/_/g, ' ')
		.replace(/\b(ecl|ead|pd|lgd|dpd|ifrs)\b/gi, (w) => w.toUpperCase())
		.replace(/^\w/, (s) => s.toUpperCase());

export const isAmount = (col: string) => /ecl|exposure|ead|balance|outstanding|amount|movement|change|limit|allowance|loss|value/i.test(col) && !/count|accounts|number|share|ratio|rate|pct|percent|days|stage$/i.test(col);
export const isShare = (col: string) => /share|ratio|rate|pct|percent|coverage/i.test(col);

export function fmtCell(col: string, v: unknown): string {
	if (v == null || v === '') return '—';
	if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v)) {
		const [y, m, d] = v.slice(0, 10).split('-').map(Number);
		return `${d} ${MONTHS[m - 1]} ${y}`;
	}
	const n = typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' && !isNaN(Number(v)) ? Number(v) : null;
	if (n == null) return String(v);
	if (/stage/i.test(col) && Number.isInteger(n) && n >= 1 && n <= 3) return `Stage ${n}`;
	if (isShare(col)) return `${(Math.abs(n) <= 1 ? n * 100 : n).toFixed(1)}%`;
	if (isAmount(col)) {
		const a = Math.abs(n);
		const s = a >= 1e9 ? `${(a / 1e9).toFixed(2)}B` : a >= 1e6 ? `${(a / 1e6).toFixed(a >= 1e7 ? 1 : 2)}M` : a >= 1e3 ? `${(a / 1e3).toFixed(1)}K` : a.toFixed(0);
		return `${n < 0 ? '−' : ''}$${s}`;
	}
	return n.toLocaleString('en-US', { maximumFractionDigits: 2 });
}

export const toNumber = (v: unknown): number | null =>
	typeof v === 'number' && Number.isFinite(v) ? v : typeof v === 'string' && v.trim() !== '' && !isNaN(Number(v)) ? Number(v) : null;
