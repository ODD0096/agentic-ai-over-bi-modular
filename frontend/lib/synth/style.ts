/* House style shared by the synthesis files (the same look as lib/report/deck.ts): violet, lime and ink on
   white, Arial (Arabic-capable, everywhere). Figures in Arabic files read as the app writes them. */

import { arabicFigures } from '@/lib/report/arabic';
import type { SynthContent } from './types';

export const C = {
	violet: '5A00DB',
	violetSoft: 'C9B8F5',
	violetTint: 'E6DCFB',
	lime: 'B6F23A',
	ink: '0B0B0F',
	muted: '6C6C76',
	card: 'F4F4F5',
	line: 'E3E3E8',
	white: 'FFFFFF',
	good: '2F8A00',
	bad: 'C4113A',
} as const;
export const FONT = 'Arial';

const AR_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
const EN_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

/** An Arabic file's text: dates in Arabic words (2026-11-30, 30 Nov 2026 → ٣٠ نوفمبر ٢٠٢٦), figures in Arabic
    digits, and names that carry a digit (Q4, SGB-00143) kept as they are. */
function arabicText(s: string): string {
	const dated = s
		.replace(/\b(\d{4})-(\d{2})-(\d{2})\b/g, (m, y: string, mo: string, d: string) =>
			Number(mo) >= 1 && Number(mo) <= 12 ? `${Number(d)} ${AR_MONTHS[Number(mo) - 1]} ${y}` : m,
		)
		.replace(/\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{4})\b/g, (_, d: string, mon: string, y: string) => `${d} ${AR_MONTHS[EN_MONTHS.indexOf(mon.toLowerCase())]} ${y}`);
	// keep Latin names with digits (Q4, IFRS9) out of the figure conversion
	return dated
		.split(/(\b[A-Za-z]+\d[A-Za-z\d]*\b)/)
		.map((part, i) => (i % 2 ? part : arabicFigures(part)))
		.join('');
}

/** Words and figures of one file: the label for a key, and any text with Arabic figures in an Arabic file. */
export function words(c: SynthContent) {
	const ar = c.lang === 'ar';
	const loc = (s: string) => (ar ? arabicText(s) : s);
	const L = (key: string, ...values: (string | number)[]) =>
		loc((c.labels[key] ?? key).replace(/\{(\d+)\}/g, (_, i: string) => String(values[Number(i)] ?? '')));
	return { ar, loc, L };
}

/** Sign of a shown difference: + up, − down; colour by meaning is the reader's to judge, the sign is always shown. */
export const isSignedFigure = (s: string) => /^[+−-]/.test(s.trim());

/** A file name from the page title: letters, digits, spaces and dashes (Arabic letters kept). */
export function fileName(title: string, ext: string, lang: string): string {
	const base = title.replace(/[^\p{L}\p{N} _-]+/gu, ' ').replace(/\s+/g, ' ').trim().slice(0, 80) || 'Canvas';
	return `${base}${lang === 'ar' ? ' (ar)' : ''}.${ext}`;
}
