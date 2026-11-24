/* Number formatting in the company's own currency. The API sends currency units; nothing here changes a figure, it
   only scales it for reading — and every money figure carries its currency and its scale on its face (€112.0M,
   AED 106.8B, €850.0K), so a reader never has to guess whether a figure is in thousands or millions. */

import { setMoneySymbol } from '@/components/packs/charts';

export type Money = { currency: string; scale: 'thousands' | 'millions' | 'units' | null };

const SYMBOL: Record<string, string> = { EUR: '€', USD: '$', GBP: '£', JPY: '¥' };

/** The currency as it prefixes a figure: "€", "$", "£", or the ISO code and a thin space ("AED 106.8B"). */
export const currencySymbol = (currency: string | null | undefined) =>
	!currency ? '' : (SYMBOL[currency.toUpperCase()] ?? `${currency.toUpperCase()}\u2009`);

/** The currency a screen reports in, for a card title: "EUR". Each figure carries its own scale. */
export const scaleLabel = (m: Money) => m.currency || '';

/** Lets the shared charts draw money axes and tooltips in this currency ("€23M"). */
export const chartMoney = (m: Money) => setMoneySymbol(currencySymbol(m.currency) || undefined);

const STEPS = [
	[1e9, 'B'],
	[1e6, 'M'],
	[1e3, 'K'],
] as const;

export function money(
	v: number | null | undefined,
	m: Money,
	opts: { sign?: boolean; digits?: number } = {},
) {
	if (v === null || v === undefined || !Number.isFinite(v)) return '—';
	const a = Math.abs(v);
	const [div, suffix] = STEPS.find(([d]) => a >= d) ?? [1, ''];
	const x = a / div;
	const digits = opts.digits ?? (div === 1 ? 0 : 1);
	const s = x.toLocaleString('en', {
		minimumFractionDigits: digits,
		maximumFractionDigits: digits,
	});
	const sign = v < 0 && Number(s.replace(/,/g, '')) !== 0 ? '−' : opts.sign && v > 0 ? '+' : '';
	return `${sign}${currencySymbol(m.currency)}${s}${suffix}`;
}

/* One number policy (audit P11): the KPI strip and the cards read in millions (€112.0M), tables in thousands with
   the unit in the column header ("Proposal, €k" → "−852"), and money inputs are typed in thousands. The API still
   sends currency units; these only scale for reading. */

/** A strip or card figure in millions: "€112.0M", "−€1.8M"; under 100k with two decimals ("€0.05M"). */
export function moneyM(v: number | null | undefined, m: Money, opts: { sign?: boolean } = {}) {
	if (v === null || v === undefined || !Number.isFinite(v)) return '—';
	const x = Math.abs(v) / 1e6;
	const digits = Math.abs(v) < 1e5 ? 2 : 1;
	const s = x.toLocaleString('en', {
		minimumFractionDigits: digits,
		maximumFractionDigits: digits,
	});
	const zero = Number(s.replace(/,/g, '')) === 0;
	const sign = v < 0 && !zero ? '−' : opts.sign && v > 0 && !zero ? '+' : '';
	return `${sign}${currencySymbol(m.currency)}${s}M`;
}

/** A table cell in thousands, grouped, without symbol or suffix: the column header says "€k" (see kUnit). */
export function moneyK(
	v: number | null | undefined,
	opts: { sign?: boolean; digits?: number } = {},
) {
	if (v === null || v === undefined || !Number.isFinite(v)) return '—';
	const digits = opts.digits ?? 0;
	const s = (Math.abs(v) / 1e3).toLocaleString('en', {
		minimumFractionDigits: digits,
		maximumFractionDigits: digits,
	});
	const zero = Number(s.replace(/,/g, '')) === 0;
	const sign = v < 0 && !zero ? '−' : opts.sign && v > 0 && !zero ? '+' : '';
	return `${sign}${s}`;
}

/** The unit a table's money column or a money input is in: "€k" ("AED k" for a currency without a symbol). */
export const kUnit = (m: Money) => {
	const sym = currencySymbol(m.currency).trim();
	return sym.length > 1 ? `${sym} k` : `${sym}k`;
};

/** A money input's value in thousands, grouped for reading ("−852" or "1,234.5"). */
export const kInput = (v: number) =>
	(v / 1e3).toLocaleString('en', { maximumFractionDigits: 1 }).replace('-', '−');

/** What a person typed in thousands ("−1,234.5", "-852", "852k") → currency units; null when it is not a number. */
export function parseK(text: string): number | null {
	const clean = text
		.replace(/[\u2212\u2013]/g, '-')
		.replace(/[,\s\u2009\u00a0]/g, '')
		.replace(/k$/i, '');
	if (!/^-?\d+(\.\d+)?$/.test(clean)) return null;
	return Math.round(Number(clean) * 1e3);
}

export const num = (v: number | null | undefined, digits = 0) =>
	v === null || v === undefined || !Number.isFinite(v)
		? '—'
		: `${v < 0 ? '−' : ''}${Math.abs(v).toLocaleString('en', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;

export const pct = (v: number | null | undefined, digits = 1, ratio = false) =>
	v === null || v === undefined || !Number.isFinite(v)
		? '—'
		: `${v < 0 ? '−' : ''}${Math.abs(ratio ? v * 100 : v).toFixed(digits)}%`;

export function value(v: number | string | null | undefined, unit: string, m: Money): string {
	if (typeof v === 'string') return v;
	switch (unit) {
		case 'currency':
			return money(v, m);
		case 'count':
			return num(v);
		case 'fte':
			return num(v, 1);
		case 'pct':
			return pct(v);
		case 'ratio':
			return pct(v, 1, true);
		case 'days':
			return v === null || v === undefined ? '—' : `${num(v, 0)} d`;
		default:
			return v === null || v === undefined ? '—' : String(v);
	}
}

/** A KPI strip figure: money in millions (the one number policy), everything else as value() reads it. */
export const stripValue = (
	v: number | string | null | undefined,
	unit: string,
	m: Money,
): string => (unit === 'currency' && typeof v !== 'string' ? moneyM(v, m) : value(v, unit, m));

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const month = (p: string) => `${MONTHS[Number(p.slice(5, 7)) - 1]} ${p.slice(2, 4)}`;
/** An as-of date in full: a month period is its last day ("2026-10" → "31 Oct 2026"), a date reads "31 Oct 2026". */
export function asOf(p: string): string {
	const y = Number(p.slice(0, 4));
	const m = Number(p.slice(5, 7));
	if (!y || !m) return p;
	const d = p.length >= 10 ? Number(p.slice(8, 10)) : new Date(Date.UTC(y, m, 0)).getUTCDate();
	return `${d} ${MONTHS[m - 1]} ${y}`;
}
/** A month in full: "Oct 2026". */
export const monthYear = (p: string) => `${MONTHS[Number(p.slice(5, 7)) - 1]} ${p.slice(0, 4)}`;

export const LINE_LABEL: Record<string, string> = {
	revenue: 'Revenue',
	cogs: 'Cost of goods sold',
	gross_profit: 'Gross profit',
	personnel: 'Personnel',
	other_opex: 'Other operating expenses',
	ebitda: 'EBITDA',
	depreciation: 'Depreciation',
	ebit: 'EBIT',
	interest: 'Interest',
	pbt: 'Profit before tax',
	tax: 'Tax',
	net_profit: 'Net profit',
	gross_margin_pct: 'Gross margin %',
	ebitda_margin_pct: 'EBITDA margin %',
	ebit_margin_pct: 'EBIT margin %',
	net_margin_pct: 'Net margin %',
	cash: 'Cash & bank',
	ar: 'Trade receivables',
	inventory: 'Inventory',
	ppe: 'Property, plant & equipment',
	other_assets: 'Other assets',
	ap: 'Trade payables',
	accrued_payroll: 'Accrued payroll',
	debt: 'Term debt',
	facility: 'Revolving facility',
	other_liabilities: 'Other liabilities',
	equity: 'Equity',
	opening_cash: 'Opening cash',
	collections: 'Collections',
	supplier_payments: 'Supplier payments',
	payroll_paid: 'Payroll paid',
	other_opex_paid: 'Other opex paid',
	interest_paid: 'Interest paid',
	tax_paid: 'Tax paid',
	cfo: 'Operating cash flow',
	capex: 'Capital expenditure',
	cfi: 'Investing cash flow',
	scheduled_repayment: 'Scheduled repayment',
	dividends: 'Dividends',
	cash_before_financing: 'Cash before financing',
	facility_draw: 'Facility draw',
	facility_repay: 'Facility repayment',
	unfunded_shortfall: 'Unfunded shortfall',
	cff: 'Financing cash flow',
	net_cash_movement: 'Net cash movement',
	closing_cash: 'Closing cash',
	opening_fte: 'Opening FTE',
	hires: 'Hires',
	exits: 'Exits',
	transfers_in: 'Transfers in',
	transfers_out: 'Transfers out',
	closing_fte: 'Closing FTE',
	avg_fte: 'Average FTE',
	salary_cost: 'Salary',
	benefits_cost: 'Benefits',
	bonus_accrual: 'Bonus accrual',
	bonus_paid: 'Bonus paid',
	personnel_cost: 'Personnel cost',
};

export const lineLabel = (l: string) => LINE_LABEL[l] ?? l.replace(/_/g, ' ');
export const isRatioLine = (l: string) => l.endsWith('_pct');
export const isFteLine = (l: string) => /fte|hires|exits|transfers/.test(l);
