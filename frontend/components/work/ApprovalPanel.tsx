'use client';

/* One approval, one object (screen audit 20 Nov 2026, priority 5): the same facts and the same in-place decision on
   Home, Work and a workspace. The facts come from the item's `approval` (work/approvals.py: the requester who started
   the process, the amount from its setup, the limit from the template's authority check); the decision goes through
   the existing decision API with its required reason. A person decides; an agent only prepared the evidence. */

import { useRef, useState } from 'react';
import { WorkError, idempotencyKey, workApi } from './api';
import type { ApprovalFacts } from './types';
import { ErrorBox, day } from './ui';
import styles from './work.module.css';

const MIN_REASON = 10; // decisions.MIN_RATIONALE

/** "USD 18 m" from 18 and "USD m"; "18 kboe/d" from 18 and "kboe/d"; the bare number when there is no unit. */
export function money(n: number, unit: string | null): string {
	const v = n.toLocaleString('en-US', { maximumFractionDigits: 2 });
	if (!unit) return v;
	const m = /^([A-Z]{3})\s+(\S+)$/.exec(unit.trim());
	return m ? `${m[1]} ${v} ${m[2]}` : `${v} ${unit}`;
}

/** Requester, amount against the authority limit, and who decides above it: one line each, from the item's rows. */
export function ApprovalFactsView({
	a,
	dueAt,
	compact = false,
}: {
	a: ApprovalFacts;
	dueAt?: string | null;
	compact?: boolean;
}) {
	const hasAmount = a.amount !== null && a.limit !== null;
	return (
		<dl className={`m-0 grid gap-1 text-[0.82rem] leading-snug ${compact ? '' : 'mt-1'}`}>
			{a.requester?.name ? (
				<div className="flex flex-wrap gap-x-1">
					<dt className="opacity-70">Requested by</dt>
					<dd className="m-0" data-no-translate>
						{a.requester.name}
					</dd>
				</div>
			) : null}
			{hasAmount ? (
				<div className="flex flex-wrap gap-x-1" title={a.basis ?? undefined}>
					<dt className="opacity-70">{a.amount_label ?? 'Amount'}</dt>
					<dd className="m-0">
						<b>{money(a.amount!, a.unit)}</b>
						{' · '}
						{a.above_limit ? 'above' : 'within'}{' '}
						{a.limit_holder ? `the ${a.limit_holder}'s` : 'the'} limit of{' '}
						{money(a.limit!, a.unit)}
						{a.above_limit && a.decides_above ? ` · ${a.decides_above} decides` : ''}
					</dd>
				</div>
			) : null}
			{!compact && a.from_line && a.to_line ? (
				<div className="flex flex-wrap gap-x-1">
					<dt className="opacity-70">From → to</dt>
					<dd className="m-0" data-no-translate>
						{a.from_line} → {a.to_line}
					</dd>
				</div>
			) : null}
			{dueAt ? (
				<div className="flex flex-wrap gap-x-1">
					<dt className="opacity-70">Due</dt>
					<dd className="m-0">{day(dueAt)}</dd>
				</div>
			) : null}
		</dl>
	);
}

/** The routes of the step as buttons; choosing one asks for the reason, which the API requires and keeps. */
export function DecideInPlace({
	itemId,
	version,
	routes,
	recommended,
	packageId,
	onDone,
}: {
	itemId: string;
	version: number;
	routes: { key: string; title: string }[];
	recommended?: string | null;
	packageId?: string | null;
	onDone?: () => void;
}) {
	const [route, setRoute] = useState<string | null>(null);
	const [reason, setReason] = useState('');
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<unknown>(null);
	const [done, setDone] = useState<string | null>(null);
	const key = useRef(idempotencyKey());
	if (!routes.length) return null;
	if (done)
		return (
			<p className={styles.small} role="status">
				Recorded: {done}. It is in the item&apos;s audit trail.
			</p>
		);
	const chosen = routes.find((r) => r.key === route) ?? null;
	const submit = async () => {
		if (!chosen) return;
		setBusy(true);
		setErr(null);
		try {
			await workApi.decide(itemId, {
				option_key: chosen.key,
				decision_package_id: packageId ?? undefined,
				rationale: reason.trim(),
				expected_work_item_version: version,
				idempotency_key: key.current,
			});
			setDone(chosen.title);
			onDone?.();
		} catch (e) {
			setErr(e);
			if (e instanceof WorkError && e.status === 409) key.current = idempotencyKey();
		} finally {
			setBusy(false);
		}
	};
	return (
		<div
			className="grid gap-2"
			onClick={(e) => e.stopPropagation()}
			onKeyDown={(e) => e.stopPropagation()}
			role="group"
			aria-label="Decide"
		>
			<div className="flex flex-wrap gap-2">
				{routes.map((r) => (
					<button
						key={r.key}
						type="button"
						className={route === r.key ? styles.primary : styles.ghost}
						aria-pressed={route === r.key}
						onClick={() => setRoute(route === r.key ? null : r.key)}
					>
						{r.title}
						{recommended === r.key ? ' · recommended' : ''}
					</button>
				))}
			</div>
			{chosen ? (
				<>
					<label className={styles.label}>
						Your reason (required)
						<textarea
							className={styles.textarea}
							value={reason}
							autoFocus
							rows={2}
							onChange={(e) => setReason(e.target.value)}
						/>
					</label>
					<div className="flex flex-wrap items-center gap-2">
						<button
							type="button"
							className={styles.primary}
							disabled={busy || reason.trim().length < MIN_REASON}
							onClick={submit}
						>
							{busy ? 'Recording…' : `Confirm: ${chosen.title}`}
						</button>
						<span className={styles.small}>
							At least {MIN_REASON} characters; kept in the audit trail. You decide,
							the agent only prepared the evidence.
						</span>
					</div>
				</>
			) : null}
			<ErrorBox error={err} />
		</div>
	);
}
