/* Figures in an Arabic deck read the way the app shows them (components/i18n/ArabicLayer.tsx):
   ١٦٥٫٧ مليون $, ٩٫٣٪, +٠٫٨ نقطة مئوية, ٣٠ يونيو ٢٠٢٦. Account ids (SGB-00143) stay Latin. */

const AR_DIGITS = '٠١٢٣٤٥٦٧٨٩';
const arDigits = (s: string) => s.replace(/[0-9]/g, (d) => AR_DIGITS[Number(d)]);
const arNumber = (s: string) => arDigits(s.replace(/,/g, '٬').replace(/\.(?=\d)/g, '٫'));

const TOKEN = /([A-Z]{2,}-\d+)|([−+-])?(\$)?(\d[\d,]*(?:\.\d+)?)( ?pp|[KMB%])?(?![A-Za-z0-9])/g;

export function arabicFigures(text: string): string {
	return text.replace(TOKEN, (m, id: string | undefined, sign: string | undefined, dollar: string | undefined, n: string, unit: string | undefined) => {
		if (id) return id;
		const u = unit?.trim();
		const word = u === 'K' ? 'ألف' : u === 'M' ? 'مليون' : u === 'B' ? 'مليار' : u === 'pp' ? 'نقطة مئوية' : '';
		const s = sign === '+' ? '+' : sign ? '−' : '';
		return `${s}${arNumber(n)}${u === '%' ? '٪' : ''}${word ? ` ${word}` : ''}${dollar ? ' $' : ''}`;
	});
}
