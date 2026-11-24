// Readable names for the things the data platform calls by code: tables, columns, version hashes. The code itself
// stays available in a tooltip (title) for the people who need it.

const SMALL = new Set([
	'usd',
	'mwh',
	'bbl',
	'mscf',
	'mmscf',
	'boe',
	'co2e',
	'tco2e',
	'it',
	'pii',
	'ecl',
]);

/** `production_daily` → "Production daily", `oil_bbl` → "Oil bbl" (units in capitals where they are acronyms). */
export function prettyName(raw: string | null | undefined): string {
	if (!raw) return '';
	const words = String(raw).split('.').pop()!.replace(/_/g, ' ').trim().split(/\s+/);
	return words
		.map((w, i) => {
			const l = w.toLowerCase();
			if (SMALL.has(l))
				return l === 'usd'
					? 'USD'
					: l === 'it'
						? 'IT'
						: l.toUpperCase() === 'PII'
							? 'PII'
							: l;
			return i === 0 ? l.charAt(0).toUpperCase() + l.slice(1) : l;
		})
		.join(' ');
}

/** A table and its measure, readable: "Downtime event · duration hours". */
export function prettySource(table: unknown, column?: unknown): string {
	const t = prettyName(String(table ?? ''));
	const c = column ? prettyName(String(column)).toLowerCase() : '';
	return c ? `${t} · ${c}` : t;
}

/** Remove version hashes and internal paths from a sentence the pipeline wrote ("data version 4c42…"). */
export function withoutCodes(text: string): string {
	return text
		.replace(/,?\s*data version [0-9a-f]{8,}/gi, '')
		.replace(/\b[0-9a-f]{16,}\b/gi, '')
		.replace(/\s{2,}/g, ' ')
		.replace(/\s+([.;,])/g, '$1');
}
