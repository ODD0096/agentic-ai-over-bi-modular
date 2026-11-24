/* The Morning brief agent's API (auto_ontology/server/work/morning_brief.py): today's brief for the signed-in person
   (stored rows only; a refresh queues a new one), and the agent's prompt with its append-only versions — the person's
   own and the organisation's default (administrators of that organisation only, re-checked by the API). */

import { call } from './api';

export type BriefBullet = {
	text: string;
	kind: 'top' | 'insight' | 'attention' | 'coming' | 'changed' | 'decide' | 'risk' | 'other';
	evidence: string[];
	/** the block's headline (briefs from before 18 Nov 2026 have none) */
	title?: string;
	/** "What we see": the figures behind it, each line checked against the cited evidence */
	why?: string[];
	/** "Next step": proposals, a person decides */
	next?: string[];
	/** the top priority's status label and owner (from 20 Nov 2026) */
	status?: string;
	owner?: string;
};
export type BriefEvidence = {
	id: string;
	statement: string;
	source_type: string;
	source_id: string;
	locator: string | null;
	link: string | null;
	as_of: string | null;
};
export type MorningBrief = {
	id: string;
	brief_date: string;
	summary: string;
	bullets: BriefBullet[];
	evidence: BriefEvidence[];
	generated_at: string | null;
	prompt_scope: 'user' | 'org' | 'code' | null;
	prompt_version: number | null;
	data_as_of: string | null;
	model: string | null;
	/** sentences the grounding check removed (not shown, only counted) */
	dropped: number;
	/** the positions of the blocks the person took off their Home */
	hidden: number[];
};
export type MorningBriefView = {
	brief: MorningBrief | null;
	pending: boolean;
	failed: { error: string | null; at: string | null } | null;
	agent: { id: string; name: string };
	prompt: { source: 'user' | 'org' | 'code'; version: number | null; id: string | null };
};

export type PromptVersion = {
	id: string;
	version: number;
	body: string;
	note: string;
	follows_default: boolean;
	restored_from: number | null;
	created_by: string;
	created_by_name: string;
	created_at: string;
};
export type EffectivePrompt = {
	body: string;
	source: 'user' | 'org' | 'code';
	version: number | null;
	id: string | null;
};
export type Limits = { min: number; max: number; note: number };
export type MyPromptView = {
	effective: EffectivePrompt;
	mine: PromptVersion[];
	org: PromptVersion[];
	org_effective: EffectivePrompt;
	code_default: string;
	limits: Limits;
	can_admin: boolean;
};
export type OrgPromptView = {
	effective: EffectivePrompt;
	versions: PromptVersion[];
	code_default: string;
	limits: Limits;
	/** people who use a prompt of their own instead of the default */
	followers: number;
};

const post = <T>(path: string, body: unknown = {}) =>
	call<T>(path, { method: 'POST', body: JSON.stringify(body) });

export const briefApi = {
	get: () => call<MorningBriefView>('/me/morning-brief'),
	refresh: () => post<MorningBriefView>('/me/morning-brief/refresh'),
	hideBlock: (briefId: string, index: number, hidden: boolean) =>
		post<MorningBriefView>(`/me/morning-brief/${encodeURIComponent(briefId)}/blocks/${index}`, {
			hidden,
		}),
	myPrompt: () => call<MyPromptView>('/me/morning-brief/prompt'),
	saveMine: (body: string, note: string) =>
		post<MyPromptView>('/me/morning-brief/prompt', { body, note }),
	restoreMine: (version: number) =>
		post<MyPromptView>('/me/morning-brief/prompt/restore', { version }),
	resetMine: () => post<MyPromptView>('/me/morning-brief/prompt/reset'),
	orgPrompt: () => call<OrgPromptView>('/admin/morning-brief/prompt'),
	saveOrg: (body: string, note: string) =>
		post<OrgPromptView>('/admin/morning-brief/prompt', { body, note }),
	restoreOrg: (version: number) =>
		post<OrgPromptView>('/admin/morning-brief/prompt/restore', { version }),
	resetOrg: () => post<OrgPromptView>('/admin/morning-brief/prompt/reset'),
};
