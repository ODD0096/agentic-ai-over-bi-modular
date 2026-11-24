/* What an answer sounds like: the chat's markdown, chart blocks and figures turned into speech. */

/** Strip what is shown but not said, and say the figures in words. */
export function speakable(text: string, lang: 'en' | 'ar' = 'en'): string {
	return sayFigures(stripForSpeech(text), lang).replace(/\s{2,}/g, ' ').trim();
}

/** What is shown but not said: chart/code blocks, tables, markdown marks, links. */
export function stripForSpeech(text: string): string {
	const t = text
		.replace(/```[\s\S]*?```/g, ' ') // chart and code blocks
		.replace(/`([^`]*)`/g, '$1')
		.replace(/^\s*\|.*\|\s*$/gm, ' ') // table rows
		.replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
		.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
		.replace(/https?:\/\/\S+/g, ' ')
		.replace(/^\s{0,3}#{1,6}\s+/gm, '')
		.replace(/^\s*[-*+]\s+/gm, '')
		.replace(/^\s*\d+\.\s+/gm, '')
		.replace(/[*_~>#]+/g, '')
		.replace(/\s*\n+\s*/g, '. ')
		.replace(/\.\s*\./g, '.');
	return t.replace(/\s{2,}/g, ' ').replace(/^[.\s]+/, '').trim();
}

const UNIT_EN: Record<string, string> = { K: 'thousand', M: 'million', B: 'billion' };
const UNIT_AR: Record<string, string> = { K: 'ألف', M: 'مليون', B: 'مليار' };
const CCY_EN: Record<string, string> = { $: 'dollars', '€': 'euros', AED: 'dirhams', SAR: 'riyals', QAR: 'Qatari riyals', KWD: 'Kuwaiti dinars', BHD: 'Bahraini dinars', OMR: 'Omani rials', EGP: 'Egyptian pounds', MAD: 'Moroccan dirhams', JOD: 'Jordanian dinars' };

/** "$165.7M" → "165.7 million dollars", "−$2.76M" → "minus 2.76 million dollars", "4.65%" → "4.65 percent". */
export function sayFigures(text: string, lang: 'en' | 'ar' = 'en'): string {
	const unit = lang === 'ar' ? UNIT_AR : UNIT_EN;
	return text
		.replace(/([−+-])?(\$|€|AED |SAR |QAR |KWD |BHD |OMR |EGP |MAD |JOD )(\d[\d,]*(?:\.\d+)?)([KMB])?\b/g, (_m, sign: string | undefined, cur: string, n: string, u: string | undefined) => {
			const c = cur.trim();
			const s = sign === '-' || sign === '−' ? (lang === 'ar' ? 'سالب ' : 'minus ') : sign === '+' ? (lang === 'ar' ? 'زائد ' : 'plus ') : '';
			const amount = `${n.replace(/,/g, '')}${u ? ` ${unit[u]}` : ''}`;
			return lang === 'ar' ? `${s}${amount} ${c === '$' ? 'دولار' : c}` : `${s}${amount} ${CCY_EN[c] ?? c}`;
		})
		.replace(/(\d)\s?%/g, lang === 'ar' ? '$1 بالمئة' : '$1 percent')
		.replace(/(\d)\s?pp\b/g, lang === 'ar' ? '$1 نقطة مئوية' : '$1 percentage points')
		.replace(/[−]/g, lang === 'ar' ? 'سالب ' : 'minus ');
}

/** Sentences of at most ~220 characters: browsers cut long utterances short. */
export function sentences(text: string, max = 220): string[] {
	// split after a full stop that ends a sentence, not inside a figure such as 165.7
	const parts = text.split(/(?<=[.!?؟])\s+|\n+/);
	const out: string[] = [];
	for (const raw of parts) {
		let p = raw.trim();
		if (!p) continue;
		while (p.length > max) {
			const cut = p.lastIndexOf(' ', max);
			out.push(p.slice(0, cut > 40 ? cut : max));
			p = p.slice(cut > 40 ? cut + 1 : max);
		}
		out.push(p);
	}
	return out;
}


/** The answer without the "How:" note on how it was found (spoken answers and Read aloud say only the answer). */
export function answerOnly(content: string): string {
	return content.replace(/\n\s*How:\s[\s\S]*$/, '').trim();
}
