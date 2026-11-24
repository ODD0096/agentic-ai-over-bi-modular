/* The report in the reader's display currency: every "$…" amount in its text is rewritten at the
   stated rate, USD-million charts are rescaled, and the method says which rate was used. The figures
   stay derived from the data (USD) by one multiplication, so the grounding of the text still holds. */

import { convertDollars, type Money } from '@/lib/money';
import type { ReportContent } from './types';

function walk<T>(v: T, m: Money): T {
	if (typeof v === 'string') return convertDollars(v, m) as T;
	if (Array.isArray(v)) return v.map((x) => walk(x, m)) as T;
	if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, walk(x, m)])) as T;
	return v;
}

export function localizeReport(content: ReportContent, m: Money | null | undefined): ReportContent {
	if (!m || m.currency === 'USD' || !(m.rate > 0)) return content;
	const out = walk(content, m);
	for (const s of Object.values(out.sections)) {
		if (s.chart.unit === 'usd_m') s.chart.series = s.chart.series.map((x) => ({ ...x, values: x.values.map((v) => v * m.rate) }));
	}
	if (out.labels.usd_m) out.labels.usd_m = out.labels.usd_m.replace(/USD|\$|دولار/g, m.currency);
	out.method = [...out.method, { figure: `Amounts in ${m.currency}`, how: `Converted from USD (the data's currency) at ${m.rate} per USD (${m.source}).` }];
	return out;
}
