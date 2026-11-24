'use client';

/* Small pieces every Work screen shares: state and readiness badges, people, dates, errors, a loader hook. */

import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { WorkError } from './api';
import type { Person, WorkItem } from './types';
import styles from './work.module.css';
import { plainError } from '@/lib/failText';

/** The one page-header pattern for the app's pages (audit X5): a large light title in sentence case, one short muted
    line under it, and the page's actions on the right. Dashboards keep their own uppercase title (the one exception);
    every other page — Work, Projects, Automations, Plugins, Forecasts, Reports, Spaces, Models, Admin — uses this. */
export function PageHeader({
	title,
	sub,
	actions,
	className = '',
}: {
	title: ReactNode;
	sub?: ReactNode;
	actions?: ReactNode;
	className?: string;
}) {
	return (
		<header className={`flex flex-wrap items-end justify-between gap-x-6 gap-y-3 ${className}`}>
			<div className="min-w-0">
				<h1 className="m-0 text-[clamp(1.9rem,3vw,2.6rem)] leading-[1.05] font-normal tracking-[-0.04em] text-[var(--ff-fg)] normal-case">
					{title}
				</h1>
				{sub ? (
					<p className="mt-2 mb-0 max-w-[72ch] text-[0.92rem] leading-snug text-[var(--ff-fg-muted)]">
						{sub}
					</p>
				) : null}
			</div>
			{actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
		</header>
	);
}

export function ago(iso: string | null | undefined): string {
	if (!iso) return '';
	const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
	if (s < 60) return 'now';
	if (s < 3600) return `${Math.floor(s / 60)}m ago`;
	if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
	if (s < 86400 * 30) return `${Math.floor(s / 86400)}d ago`;
	return day(iso);
}

export function day(iso: string | null | undefined): string {
	if (!iso) return '';
	const d = new Date(iso);
	if (Number.isNaN(d.getTime())) return iso;
	return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

export function when(iso: string | null | undefined): string {
	if (!iso) return '';
	const d = new Date(iso);
	if (Number.isNaN(d.getTime())) return iso;
	return d.toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
		timeZoneName: 'short',
	});
}

export function initials(name: string): string {
	return (
		name
			.split(/[\s@._-]+/)
			.filter(Boolean)
			.slice(0, 2)
			.map((p) => p[0]!.toUpperCase())
			.join('') || '?'
	);
}

/** A person's name for the screen, never an e-mail address (audit W5, H2): an account whose name is still its
    e-mail shows the part before the @ in words ("admin@nvidia.com" → "Admin"). */
export function personName(person: Pick<Person, 'name'> | null | undefined, fallback = ''): string {
	const n = person?.name?.trim() ?? '';
	if (!n) return fallback;
	if (!n.includes('@')) return n;
	return n
		.split('@')[0]!
		.split(/[._-]+/)
		.filter(Boolean)
		.map((w) => w[0]!.toUpperCase() + w.slice(1))
		.join(' ');
}

export function Avatar({ person, id }: { person?: Person | null; id?: string | null }) {
	const name = personName(person, id ? 'Someone' : '?');
	return (
		<span className={styles.avatar} title={name} data-no-translate>
			{initials(name)}
		</span>
	);
}

/* Status as a dot and its words, never a coloured chip per card (audit W6): one quiet line, the dot carries the tone. */
const STATE_DOT: Record<string, string> = {
	AWAITING_APPROVAL: styles.dotInk,
	IN_REVIEW: styles.dotInk,
	BLOCKED: styles.dotBad,
	WAITING_INPUT: styles.dotWarn,
	COMPLETED: styles.dotOk,
	CANCELED: styles.dotMuted,
	IN_PROGRESS: styles.dotInk,
};

export function StateBadge({ item }: { item: Pick<WorkItem, 'state' | 'state_label'> }) {
	return (
		<span className={styles.status}>
			<span
				className={`${styles.statusDot} ${STATE_DOT[item.state] ?? styles.dotMuted}`}
				aria-hidden
			/>
			{item.state_label ?? item.state}
		</span>
	);
}

/* AI readiness as a small mark with its words for the screen reader and on hover (audit W6). */
const READY: Record<string, [string, string, string]> = {
	queued: ['AI queued', '◌', styles.readyMuted],
	preparing: ['AI preparing', '◌', styles.readyMuted],
	prepared: ['AI prepared', '✦', styles.readyOk],
	needs_evidence: ['Needs evidence', '!', styles.readyWarn],
	failed: ['AI preparation failed', '×', styles.readyBad],
};

export function ReadinessBadge({ readiness }: { readiness: string }) {
	const r = READY[readiness];
	return r ? (
		<span className={`${styles.ready} ${r[2]}`} title={r[0]} role="img" aria-label={r[0]}>
			{r[1]}
		</span>
	) : null;
}

/** Priority as ink words, only when it is urgent or high (audit W6). */
export function PriorityText({ item }: { item: Pick<WorkItem, 'priority' | 'priority_label'> }) {
	return item.priority > 0 && item.priority <= 2 ? (
		<span className={styles.prio}>{item.priority_label}</span>
	) : null;
}

const VERIFY: Record<string, string> = {
	VERIFIED: styles.badgeOk,
	PARTIALLY_VERIFIED: styles.badgeWarn,
	PENDING: styles.badge,
	UNSUPPORTED: styles.badgeBad,
	MISSING: styles.badgeBad,
	STALE: styles.badgeWarn,
	CONTRADICTED: styles.badgeBad,
	UNAVAILABLE: styles.badgeWarn,
	RESTRICTED: styles.badge,
	INSUFFICIENT_EVIDENCE: styles.badgeWarn,
	DRAFT: styles.badge,
};

export function VerifyBadge({ state }: { state: string }) {
	return (
		<span className={VERIFY[state] ?? styles.badge}>
			{state.replace(/_/g, ' ').toLowerCase()}
		</span>
	);
}

export function ErrorBox({ error }: { error: unknown }) {
	if (!error) return null;
	const e = error instanceof WorkError ? error : null;
	return (
		<div className={styles.error} role="alert">
			{plainError(error)}
			{e?.errors?.length ? (
				<ul>
					{e.errors.map((x) => (
						<li key={x}>{x}</li>
					))}
				</ul>
			) : null}
			{e?.gates?.length ? (
				<ul>
					{e.gates
						.filter((g) => !g.ok)
						.map((g) => (
							<li key={g.name}>
								<b>{g.label}:</b> {g.detail}
							</li>
						))}
				</ul>
			) : null}
		</div>
	);
}

/** Load once and on demand; keeps the last data while reloading. */
export function useLoad<T>(
	fn: () => Promise<T>,
	deps: unknown[],
): { data: T | null; error: unknown; reload: () => void; loading: boolean } {
	const [data, setData] = useState<T | null>(null);
	const [error, setError] = useState<unknown>(null);
	const [loading, setLoading] = useState(true);
	const fnRef = useRef(fn);
	fnRef.current = fn;
	const reload = useCallback(() => {
		setLoading(true);
		fnRef
			.current()
			.then((d) => {
				setData(d);
				setError(null);
			})
			.catch((e: unknown) => setError(e))
			.finally(() => setLoading(false));
	}, []);
	useEffect(() => {
		reload();
		// eslint-disable-next-line react-hooks/exhaustive-deps -- the caller names what the load depends on
	}, deps);
	return { data, error, reload, loading };
}

/** A small dialog asking for one line of text (a reason), with a minimum length. */
export function ReasonDialog({
	title,
	label,
	min = 5,
	confirm,
	onCancel,
	onConfirm,
}: {
	title: string;
	label: string;
	min?: number;
	confirm: string;
	onCancel: () => void;
	onConfirm: (reason: string) => void;
}) {
	const [v, setV] = useState('');
	return (
		<div
			className={styles.scrim}
			role="presentation"
			onMouseDown={(e) => e.target === e.currentTarget && onCancel()}
		>
			<div className={styles.dialog} role="dialog" aria-modal="true" aria-label={title}>
				<h2 className={styles.h3}>{title}</h2>
				<label className={styles.label}>
					{label}
					<textarea
						className={styles.textarea}
						value={v}
						autoFocus
						onChange={(e) => setV(e.target.value)}
					/>
				</label>
				<p className={styles.small}>
					At least {min} characters. It is kept in the audit trail.
				</p>
				<div className={styles.row}>
					<button
						type="button"
						className={styles.primary}
						disabled={v.trim().length < min}
						onClick={() => onConfirm(v.trim())}
					>
						{confirm}
					</button>
					<button type="button" className={styles.ghost} onClick={onCancel}>
						Cancel
					</button>
				</div>
			</div>
		</div>
	);
}

export const MODULE_LABEL: Record<string, string> = {
	budgeting_fpa: 'Budgeting & FP&A',
	// work items made before the FP&A cockpit merged into Budgeting & FP&A (20 Nov 2026)
	fpa_cockpit: 'Budgeting & FP&A',
	ecl: 'ECL',
	credit_risk: 'Credit risk',
	operations: 'Operations',
	commercial: 'Commercial',
	supply_chain: 'Supply chain',
	hse: 'HSE',
	executive: 'Executive',
};

export const TYPE_LABEL: Record<string, string> = {
	task: 'Task',
	investigation: 'Investigation',
	form: 'Form',
	review: 'Review',
	decision: 'Decision',
	approval: 'Approval',
	exception: 'Exception',
	evidence_request: 'Evidence request',
	agent_task: 'Agent task (legacy)',
	automation_report: 'Automated report (legacy)',
};

/** A readable name for an id the API did not name: "approval_policy" → "Approval policy". Never the raw snake_case id;
    known modules come from MODULE_LABEL first (moduleName). */
export function humanize(id: string | null | undefined): string {
	if (!id) return '';
	const t = id
		.replace(/^[a-z]+:/, '')
		.replace(/[_.-]+/g, ' ')
		.trim();
	if (!t) return id;
	// known abbreviations keep their form (fpa → FP&A, ai → AI …) instead of "Fpa"
	const ABBR: Record<string, string> = {
		fpa: 'FP&A',
		ai: 'AI',
		bu: 'BU',
		kpi: 'KPI',
		pl: 'P&L',
		bs: 'BS',
		cf: 'CF',
	};
	const words = t
		.toLowerCase()
		.split(' ')
		.map((w) => ABBR[w] ?? w);
	const out = words.join(' ');
	return out[0]!.toUpperCase() + out.slice(1);
}

/** The display name of a module (audit W1): "budgeting_fpa" → "Budgeting & FP&A". */
export function moduleName(id: string | null | undefined): string {
	if (!id) return '';
	return MODULE_LABEL[id] ?? humanize(id);
}

/** A work item title without a raw gate code: "G1 · Cycle scope ready" → "Gate 1 — Cycle scope ready" (audit W1). */
export function displayTitle(title: string): string {
	return title.replace(/^G(\d+)\s*[·:-]\s*/, 'Gate $1 — ');
}
