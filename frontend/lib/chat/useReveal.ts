'use client';

/* Shows a newly arrived answer word by word, as ChatGPT does. The whole text is already here when it
   starts (the agent writes its answer together with the query), so this paces the reading rather than
   the model; it never takes longer than about two seconds, and people who ask for reduced motion get
   the text at once. Answers loaded from history are shown whole. */

import { useEffect, useState } from 'react';

const TICK_MS = 30;
const MAX_TICKS = 70;

export function useReveal(text: string, live: boolean): { shown: string; done: boolean } {
	const words = text.split(/(\s+)/); // keep the spaces, so the markdown stays as written
	const total = words.length;
	const [still] = useState(
		() => !live || (typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches),
	);
	const [count, setCount] = useState(() => (still ? total : 0));

	useEffect(() => {
		if (still) return;
		const step = Math.max(2, Math.ceil(total / MAX_TICKS));
		const t = setInterval(() => {
			setCount((c) => {
				const next = Math.min(total, c + step);
				if (next >= total) clearInterval(t);
				return next;
			});
		}, TICK_MS);
		return () => clearInterval(t);
	}, [still, total]);

	const done = count >= total;
	return { shown: done ? text : words.slice(0, count).join(''), done };
}
