/* The model and reasoning chosen in the chat box: Claude models run through the Claude CLI, GPT models through
   the Codex CLI (the owner's ChatGPT login), both on the Mac the app runs on. Kept in this browser; sent with
   every question as pick~<engine>~<model>~<effort>. Empty means the app's default (Claude Sonnet, medium). */

import { useSyncExternalStore } from 'react';

export type Engine = 'claude' | 'codex';
export type Pick = { engine: Engine; model: string; label: string; effort: string } | null;
export type ModelOption = { engine: Engine; id: string; label: string; efforts: string[]; default: string };

/** What is offered when the list from the proxy cannot be read. */
export const CLAUDE_MODELS: ModelOption[] = [
	{ engine: 'claude', id: 'opus', label: 'Claude Opus 5.5', efforts: ['low', 'medium', 'high', 'max'], default: 'medium' },
	{ engine: 'claude', id: 'sonnet', label: 'Claude Sonnet 5.5', efforts: ['low', 'medium', 'high', 'max'], default: 'medium' },
	{ engine: 'claude', id: 'haiku', label: 'Claude Haiku 5.5', efforts: ['low', 'medium', 'high', 'max'], default: 'medium' },
];

const KEY = 'ecl.chat.model';
const listeners = new Set<() => void>();
let cached: Pick | undefined;

function read(): Pick {
	if (cached !== undefined) return cached;
	try {
		const raw = localStorage.getItem(KEY);
		cached = raw ? (JSON.parse(raw) as Pick) : null;
	} catch {
		cached = null;
	}
	return cached;
}

export function setPick(p: Pick) {
	cached = p;
	try {
		if (p) localStorage.setItem(KEY, JSON.stringify(p));
		else localStorage.removeItem(KEY);
	} catch {
		/* kept for this visit */
	}
	listeners.forEach((l) => l());
}

export function usePick(): Pick {
	return useSyncExternalStore(
		(l) => {
			listeners.add(l);
			return () => listeners.delete(l);
		},
		read,
		() => null,
	);
}

/** As the API takes it, or undefined for the default. */
export function pickParam(): string | undefined {
	const p = typeof window === 'undefined' ? null : read();
	return p ? `pick~${p.engine}~${p.model}~${p.effort}` : undefined;
}
