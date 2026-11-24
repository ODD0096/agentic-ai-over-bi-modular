/* The tools chosen in the chat composer (ADR-20): [] is Auto. Kept per person on the server (GET/PUT /api/chat/tools)
   and sent with every question, where the chat route enforces it. */

import { useSyncExternalStore } from 'react';

export type ChatTool = { id: string; title: string; detail: string; available: boolean; reason: string };
type State = { tools: ChatTool[]; selected: string[]; loaded: boolean };

const listeners = new Set<() => void>();
let state: State = { tools: [], selected: [], loaded: false };

function set(next: State) {
	state = next;
	listeners.forEach((l) => l());
}

export async function loadTools(lang: string): Promise<void> {
	const res = await fetch(`/api/chat/tools?lang=${lang === 'nl' ? 'nl' : 'en'}`, { cache: 'no-store' }).catch(() => null);
	if (!res?.ok) return;
	const d = (await res.json()) as { tools: ChatTool[]; selected: string[] };
	set({ tools: d.tools, selected: d.selected, loaded: true });
}

/** Save the choice ([] = Auto). Throws with the server's reason when a tool cannot be chosen. */
export async function saveTools(selected: string[]): Promise<void> {
	const res = await fetch('/api/chat/tools', {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ tools: selected }),
	});
	const d = await res.json().catch(() => ({}));
	if (!res.ok) throw new Error((d as { detail?: string }).detail ?? 'Not saved, try again');
	set({ tools: (d as { tools: ChatTool[] }).tools, selected: (d as { selected: string[] }).selected, loaded: true });
}

export function useTools(): State {
	return useSyncExternalStore(
		(l) => {
			listeners.add(l);
			return () => listeners.delete(l);
		},
		() => state,
		() => state,
	);
}

/** As the chat request takes it: the chosen tools ([] = Auto), or undefined before the choice is known. */
export function toolsParam(): string[] | undefined {
	return state.loaded ? state.selected : undefined;
}
