import { sayFigures, speakable, stripForSpeech } from './speakable';

/* The agent writes its answers in English (the data agent works in English); in Arabic the voice says
   them in Arabic, translated sentence by sentence through the app's translation service (stored, so a
   sentence is translated once). Figures stay as written. */

export async function toArabic(text: string): Promise<string> {
	if (/[؀-ۿ]/.test(text)) return text;
	const parts = text.split(/(?<=[.!?])\s+/).filter(Boolean).slice(0, 30);
	if (!parts.length) return text;
	try {
		const res = await fetch('/api/i18n/translate', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ texts: parts }),
		});
		if (!res.ok) return text;
		const { entries } = (await res.json()) as { entries: Record<string, string> };
		return parts.map((p) => entries[p] ?? p).join(' ');
	} catch {
		return text;
	}
}

/** Arabic as the agent says it in its dialect (Emirati, Egyptian …), figures unchanged; stored once. */
export async function toDialect(text: string, dialect: string, gender: 'male' | 'female'): Promise<string> {
	if (!dialect || dialect === 'msa') return text;
	const parts = text.split(/(?<=[.!?؟])\s+/).filter(Boolean).slice(0, 30);
	if (!parts.length) return text;
	try {
		const res = await fetch('/api/i18n/dialect', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ texts: parts, dialect, gender }),
		});
		if (!res.ok) return text;
		const { entries } = (await res.json()) as { entries: Record<string, string> };
		return parts.map((p) => entries[p] ?? p).join(' ');
	} catch {
		return text;
	}
}

/** The text the voice says: in Arabic, translated first, spoken in the agent's dialect, then its
    figures said in Arabic words. The written answer in the chat stays standard Arabic. */
export async function spokenText(raw: string, lang: 'en' | 'ar', voice?: { dialect?: string; gender?: 'male' | 'female' }): Promise<string> {
	if (lang !== 'ar') return speakable(raw, 'en');
	const plain = stripForSpeech(raw);
	const ar = /[\u0600-\u06FF]/.test(plain) ? plain : await toArabic(plain);
	const spoken = voice?.dialect ? await toDialect(ar, voice.dialect, voice.gender ?? 'male') : ar;
	return sayFigures(spoken, 'ar').replace(/\s{2,}/g, ' ').trim();
}
