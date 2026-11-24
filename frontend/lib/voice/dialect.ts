/* How the agent sounds: its Arabic dialect and its voice follow the figure you chose (Rashid speaks
   Emirati, Nour Egyptian, Salma Moroccan …) unless you choose otherwise in Personalization. The dialect
   sets the speech-recognition locale, the system voice preferred, and how spoken answers are phrased. */

import { AGENT_FIGURES, type AgentLook } from '@/components/personal/agents';

export type Dialect = 'msa' | 'ae' | 'sa' | 'qa' | 'kw' | 'eg' | 'levant' | 'ma';
export type Gender = 'male' | 'female';

export const DIALECTS: Record<Dialect, { label: string; locale: string }> = {
	msa: { label: 'Modern Standard Arabic', locale: 'ar-SA' },
	ae: { label: 'Emirati Arabic', locale: 'ar-AE' },
	sa: { label: 'Saudi Arabic', locale: 'ar-SA' },
	qa: { label: 'Qatari Arabic', locale: 'ar-QA' },
	kw: { label: 'Kuwaiti Arabic', locale: 'ar-KW' },
	eg: { label: 'Egyptian Arabic', locale: 'ar-EG' },
	levant: { label: 'Levantine Arabic', locale: 'ar-JO' },
	ma: { label: 'Moroccan Arabic (Darija)', locale: 'ar-MA' },
};

export type VoiceProfile = {
	dialect: Dialect;
	gender: Gender;
	/** BCP-47 locale for recognition and the preferred voice in Arabic */
	locale: string;
	label: string;
	/** true when it follows the figure */
	auto: boolean;
};

/** The figure's own dialect and voice (uploaded pictures and classic figures: standard Arabic, male). */
export function figureVoice(look: AgentLook | null | undefined): { dialect: Dialect; gender: Gender } {
	const id = look && look.kind === 'figure' && 'id' in look ? look.id : 'salma';
	const f = AGENT_FIGURES.find((x) => x.id === id);
	return { dialect: f?.dialect ?? 'msa', gender: f?.gender ?? 'male' };
}

export function voiceProfile(
	look: AgentLook | null | undefined,
	settings?: { dialect?: string; voice_gender?: string } | null,
): VoiceProfile {
	const fig = figureVoice(look);
	const chosen = settings?.dialect && settings.dialect !== 'auto' && settings.dialect in DIALECTS ? (settings.dialect as Dialect) : null;
	const dialect = chosen ?? fig.dialect;
	const gender = settings?.voice_gender === 'male' || settings?.voice_gender === 'female' ? settings.voice_gender : fig.gender;
	return { dialect, gender, locale: DIALECTS[dialect].locale, label: DIALECTS[dialect].label, auto: !chosen };
}
