/* Visemes: the mouth shapes the agent's figure can make, and how text maps onto them.

   The set is the classic 2D one (closed, open, wide, round, pucker, lip-on-teeth, tongue/teeth),
   enough for a toy-style figure. The browser speech engine times them from the text (word by word);
   a realtime engine can send them from the audio itself (e.g. an audio-worklet viseme detector) — the
   figure does not care where they come from. */

export type Viseme = 'rest' | 'M' | 'A' | 'E' | 'I' | 'O' | 'U' | 'F' | 'L';

/** How open the mouth is for a viseme (0–1): drives the head bob and the "speaking energy". */
export const OPENNESS: Record<Viseme, number> = { rest: 0, M: 0.05, F: 0.25, L: 0.4, E: 0.45, I: 0.35, U: 0.4, O: 0.7, A: 1 };

const LATIN: [RegExp, Viseme][] = [
	[/[aàáâä]/i, 'A'],
	[/[eèéêë]/i, 'E'],
	[/[iìíîïy]/i, 'I'],
	[/[oòóôö]/i, 'O'],
	[/[uùúûüwq]/i, 'U'],
	[/[mbp]/i, 'M'],
	[/[fv]/i, 'F'],
	[/[a-z0-9]/i, 'L'],
];
const ARABIC: [RegExp, Viseme][] = [
	[/[اآأإىةه]/, 'A'],
	[/[يئ]/, 'E'],
	[/[وؤ]/, 'U'],
	[/[مبپ]/, 'M'],
	[/[ف]/, 'F'],
	[/[؀-ۿ]/, 'L'],
];

/** The viseme for one character (letters only; anything else closes the mouth). */
export function visemeOf(ch: string): Viseme {
	for (const [re, v] of /[؀-ۿ]/.test(ch) ? ARABIC : LATIN) if (re.test(ch)) return v;
	return 'rest';
}

/** A word as a timed viseme sequence: one shape per sounding letter, consonant runs merged. */
export function wordVisemes(word: string): Viseme[] {
	const out: Viseme[] = [];
	for (const ch of word) {
		const v = visemeOf(ch);
		if (v === 'rest') continue;
		// two consonant shapes in a row read as one; vowels always show
		if (out.length && out[out.length - 1] === v && (v === 'L' || v === 'M')) continue;
		out.push(v);
	}
	return out.length ? out : ['L'];
}

/** A rough speaking time for a word at rate 1 (ms): what the browser does not tell us. */
export const wordMs = (word: string, rate = 1) => Math.min(900, Math.max(160, word.replace(/[^\p{L}\p{N}]/gu, '').length * 68)) / rate;
