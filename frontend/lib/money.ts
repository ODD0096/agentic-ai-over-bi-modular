/* Amounts as the reader wants to see them. The data is in USD; a chosen display currency converts at
   a stated rate: the official peg for pegged Gulf currencies, or a rate an administrator set (with its
   date and source) for the others. Every converted figure can say where its rate came from. */

export type Money = { currency: string; rate: number; symbol: string; source: string };

export const USD: Money = { currency: 'USD', rate: 1, symbol: '$', source: 'Data currency' };

const SYMBOL: Record<string, string> = { USD: '$', EUR: '€' };
export const symbolOf = (ccy: string) => SYMBOL[ccy] ?? `${ccy} `;

/** 165,660,000 USD -> "$165.7M" / "AED 608.4M"; `signed` adds + or −; `digits` overrides the decimals. */
export function fmtMoney(usd: number, m: Money = USD, opts: { signed?: boolean; digits?: number; compact?: boolean } = {}): string {
	if (!Number.isFinite(usd)) return '—';
	const v = usd * (m.rate || 1);
	const a = Math.abs(v);
	const compact = opts.compact ?? true;
	let body: string;
	if (!compact) body = a.toLocaleString('en-US', { maximumFractionDigits: opts.digits ?? 0 });
	else if (a >= 1e9) body = `${(a / 1e9).toFixed(opts.digits ?? 2)}B`;
	else if (a >= 1e6) body = `${(a / 1e6).toFixed(opts.digits ?? (a >= 1e7 ? 1 : 2))}M`;
	else if (a >= 1e3) body = `${(a / 1e3).toFixed(opts.digits ?? 1)}K`;
	else body = a.toFixed(opts.digits ?? 0);
	const sign = v < 0 ? '−' : opts.signed && v > 0 ? '+' : '';
	return `${sign}${m.symbol}${body}`;
}

/** "Converted from USD at 3.6725 (official peg)" — the line a converted view shows once. */
export const moneyNote = (m: Money) => (m.currency === 'USD' ? '' : `${m.currency} converted from USD at ${m.rate} (${m.source}).`);

/** A USD amount as the app writes it: $165.7M, −$2.76M, +$850.30K, $3.46B, $19,530 */
export const DOLLAR = /([−+-])?\$(\d[\d,]*(?:\.\d+)?)([KMB])?(?![\w])/g;

/** Rewrite every "$…" amount in a text into the reader's currency (same precision, rescaled unit). */
export function convertDollars(text: string, m: Money): string {
	if (m.currency === 'USD' || !text.includes('$')) return text;
	return text.replace(DOLLAR, (_all, sign: string | undefined, num: string, unit: string | undefined) => {
		const n = Number(num.replace(/,/g, '')) * (unit === 'B' ? 1e9 : unit === 'M' ? 1e6 : unit === 'K' ? 1e3 : 1);
		const decimals = (num.split('.')[1] ?? '').length;
		const v = n * m.rate;
		const [div, u] = v >= 1e9 ? [1e9, 'B'] : v >= 1e6 ? [1e6, 'M'] : v >= 1e3 && unit ? [1e3, 'K'] : [1, ''];
		const body = u ? (v / div).toFixed(Math.max(decimals, 1)) : v.toLocaleString('en-US', { maximumFractionDigits: decimals });
		const s = sign === '-' ? '−' : (sign ?? '');
		return `${s}${m.symbol}${body}${u}`;
	});
}
