'use client';

/* The user criteria rubric (served by the API from one definition: tests_api.RUBRIC), and the
   1–5 score picker used on test runs and on chat answers. */

import { useEffect, useState } from 'react';
import { answerReviewBrowserService } from '@core/services/browser/answerReview';

export type Criterion = { id: string; name: string; question: string; priority: 'P0' | 'P1' };
export type AiScore = { score: number; reason: string } | null;
export type Rubric = {
	applies?: string[];
	scores?: Record<string, AiScore>;
	na?: string[];
	judged_at?: string;
	error?: string;
};
export type Scores = Record<string, number>;

let cache: Promise<Criterion[]> | null = null;

/** The ten criteria, read once per page. */
export function loadCriteria(): Promise<Criterion[]> {
	cache ??= answerReviewBrowserService
		.listCriteria()
		.then((r) => (r.ok ? (r.json() as Promise<{ criteria: Criterion[] }>) : { criteria: [] }))
		.then((d) => {
			if (!d.criteria.length) cache = null;
			return d.criteria;
		})
		.catch(() => {
			cache = null;
			return [];
		});
	return cache;
}

export function useCriteria(enabled = true): Criterion[] | null {
	const [c, setC] = useState<Criterion[] | null>(null);
	useEffect(() => {
		if (!enabled) return;
		let live = true;
		loadCriteria().then((v) => live && setC(v));
		return () => {
			live = false;
		};
	}, [enabled]);
	return c;
}

export const SCORE_WORD = ['', 'Fails', 'Weak', 'Acceptable', 'Good', 'Excellent'];

/** One criterion's 1–5 rating: a radio group of five small buttons (click the chosen one again to clear). */
export function ScorePicker({
	label,
	value,
	onChange,
	className,
	btnClass,
	onClass,
}: {
	label: string;
	value: number | undefined;
	onChange: (v: number | undefined) => void;
	className?: string;
	btnClass?: string;
	onClass?: string;
}) {
	return (
		<span className={className} role="radiogroup" aria-label={label}>
			{[1, 2, 3, 4, 5].map((n) => (
				<button
					key={n}
					type="button"
					role="radio"
					aria-checked={value === n}
					aria-label={`${n} — ${SCORE_WORD[n]}`}
					title={SCORE_WORD[n]}
					className={`${btnClass ?? ''} ${value === n ? (onClass ?? '') : ''}`}
					onClick={() => onChange(value === n ? undefined : n)}
				>
					{n}
				</button>
			))}
		</span>
	);
}

/** The tone of a score for colour: 4–5 good, 3 middling, 1–2 poor. */
export const scoreTone = (n: number | null | undefined) =>
	n == null ? 'none' : n >= 4 ? 'good' : n >= 3 ? 'mid' : 'poor';
