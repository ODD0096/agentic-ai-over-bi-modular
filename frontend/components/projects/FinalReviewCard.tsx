'use client';

/* The workflow reviewer's final check after a gate decision (Work gate review), in the Project Space: an advisory,
   a blocker or an unavailable review waits for the module's super-approver, who accepts the advisory, sends the gate
   back or retries — with a reason, recorded in the audit trail. Without this card a new-module process waits on
   "reviewing" with no place to act (the legacy FP&A workspace screen used to hold it). */

import { useCallback, useEffect, useState } from 'react';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import { ReasonField } from '@/components/fpa/ui';
import { call, idempotencyKey } from '@/components/work/api';

type Finding = { claim?: string; severity?: string; evidence?: unknown };
type Review = {
	id: string;
	gate_id: string;
	gate_name?: string;
	label?: string;
	status: string;
	candidate?: { ref?: string; hash?: string };
	resolutions: unknown[];
	review: { status: string; summary?: string; findings?: Finding[] | string } | null;
};

const WAITING = new Set(['ADVISORY', 'BLOCKER', 'UNAVAILABLE']);
const ACTIONS: { id: string; label: string; when: string[]; primary?: boolean }[] = [
	{ id: 'accept_advisory', label: 'Accept and continue', when: ['ADVISORY'], primary: true },
	{ id: 'retry', label: 'Run the review again', when: ['UNAVAILABLE'], primary: true },
	{ id: 'send_back', label: 'Send the gate back', when: ['ADVISORY', 'BLOCKER', 'UNAVAILABLE'] },
];

function findingsOf(r: Review): Finding[] {
	const f = r.review?.findings;
	if (Array.isArray(f)) return f;
	if (typeof f === 'string') {
		try {
			const v = JSON.parse(f);
			return Array.isArray(v) ? v : [];
		} catch {
			return [];
		}
	}
	return [];
}

export function FinalReviewCard({
	processId,
	readOnly,
}: {
	processId: string;
	readOnly?: boolean;
}) {
	const [review, setReview] = useState<Review | null>(null);
	const [reason, setReason] = useState('');
	const [busy, setBusy] = useState(false);
	const [msg, setMsg] = useState<string | null>(null);

	const load = useCallback(() => {
		call<{ reviews: Review[] }>(`/processes/${encodeURIComponent(processId)}`)
			.then((v) => {
				// newest first: only the latest review of a gate can wait for a person
				const r = v.reviews?.[0];
				setReview(
					r && r.review && WAITING.has(r.review.status) && !r.resolutions?.length
						? r
						: null,
				);
			})
			.catch(() => setReview(null));
	}, [processId]);
	useEffect(load, [load]);

	if (!review || !review.review) return null;
	const status = review.review.status;
	const act = async (action: string) => {
		setBusy(true);
		setMsg(null);
		try {
			await call(`/work/reviews/${encodeURIComponent(review.id)}/resolve`, {
				method: 'POST',
				headers: { 'content-type': 'application/json' },
				body: JSON.stringify({ action, reason, idempotency_key: idempotencyKey() }),
			});
			setReason('');
			load();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const findings = findingsOf(review);
	return (
		<section
			className={`${E.glassLook} mt-3 flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface-2)] p-4`}
			aria-label="Final review after the gate"
		>
			<b className="text-[0.95rem]">
				Final review of {review.gate_id}
				{review.gate_name ? ` · ${review.gate_name}` : ''}
			</b>
			<p className="text-[0.85rem]">
				{status === 'ADVISORY'
					? 'The workflow reviewer found points to weigh. The decision stands until you accept them or send the gate back.'
					: status === 'BLOCKER'
						? 'The workflow reviewer found a blocking point: the gate goes back for rework.'
						: 'The review could not run. Run it again or send the gate back.'}
			</p>
			{review.review.summary ? (
				<p className="text-[0.82rem] text-[var(--ff-fg-muted)]">{review.review.summary}</p>
			) : null}
			{findings.length ? (
				<ul className="flex flex-col gap-1 text-[0.82rem]">
					{findings.slice(0, 6).map((f, i) => (
						<li key={i}>· {f.claim ?? 'A finding without a claim'}</li>
					))}
				</ul>
			) : null}
			{readOnly ? null : (
				<>
					<ReasonField value={reason} onChange={setReason} />
					<div className="flex flex-wrap gap-2">
						{ACTIONS.filter((a) => a.when.includes(status)).map((a) => (
							<button
								key={a.id}
								type="button"
								className={a.primary ? E.limeBtn : E.ghostBtn}
								disabled={busy || reason.trim().length < 10}
								onClick={() => void act(a.id)}
							>
								{a.label}
							</button>
						))}
					</div>
				</>
			)}
			{msg ? (
				<p className="text-[0.82rem]" role="status">
					{msg}
				</p>
			) : null}
		</section>
	);
}
