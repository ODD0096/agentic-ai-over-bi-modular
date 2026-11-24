/* The agent's live mouth and voice level, outside React state: the speech engine writes it many times
   a second, and only the figure (useSyncExternalStore) re-renders. */

import type { Viseme } from './visemes';

export type Mouth = { viseme: Viseme; open: number; level: number };
export type MouthStore = {
	get: () => Mouth;
	set: (p: Partial<Mouth>) => void;
	subscribe: (fn: () => void) => () => void;
};

export function createMouth(): MouthStore {
	let state: Mouth = { viseme: 'rest', open: 0, level: 0 };
	const fns = new Set<() => void>();
	return {
		get: () => state,
		set: (p) => {
			if (Object.entries(p).every(([k, v]) => state[k as keyof Mouth] === v)) return;
			state = { ...state, ...p };
			fns.forEach((fn) => fn());
		},
		subscribe: (fn) => {
			fns.add(fn);
			return () => {
				fns.delete(fn);
			};
		},
	};
}
