'use client';

/* Shared FP&A UI: loading a resource, the KPI strip, status labels, the empty and "needs setup" states, and one
   accessible dialog (modal or right-hand inspector) with a focus trap, Escape to close and focus returned. */

import {
	useCallback,
	useEffect,
	useRef,
	useState,
	useSyncExternalStore,
	type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';
import w from '@/components/work/work.module.css';
import { FpaError, fpa } from './api';
import s from './fpa.module.css';
import { stripValue as fmtValue, type Money } from './format';
import type { Tile } from './types';

export function useFpa<T>(path: string | null) {
	const [data, setData] = useState<T | null>(null);
	const [error, setError] = useState<FpaError | null>(null);
	const [loading, setLoading] = useState(!!path);
	const [nonce, setNonce] = useState(0);
	useEffect(() => {
		if (!path) return;
		let live = true;
		fpa<T>(path)
			.then((d) => {
				if (!live) return;
				setData(d);
				setError(null);
			})
			.catch((e: unknown) => {
				if (live) setError(e instanceof FpaError ? e : new FpaError(500, String(e)));
			})
			.finally(() => live && setLoading(false));
		return () => {
			live = false;
		};
	}, [path, nonce]);
	const reload = useCallback(() => {
		setLoading(true);
		setNonce((n) => n + 1);
	}, []);
	return { data, error, loading, reload, setData };
}

export function Problem({ error }: { error: FpaError }) {
	if (error.needsSetup || error.code === 'MISSING_INPUT')
		return (
			<div className={w.empty} role="status">
				<b>Needs setup</b>
				<p className={w.muted}>{error.message}</p>
			</div>
		);
	if (error.status === 403) return <NoAccess message={error.message} />;
	return (
		<p className={w.error} role="alert">
			{error.message}
		</p>
	);
}

// a permission code ("fpa:read") is for the audit, not for a person: such a message is replaced by plain words
const CODE = /\bfpa:[a-z_:]+/i;

/** The no-access state of an FP&A screen: what the person cannot see and who can change that, in plain words. */
export function NoAccess({
	what = 'FP&A dashboards',
	message,
}: {
	what?: string;
	message?: string;
}) {
	const text =
		message && !CODE.test(message)
			? message
			: `You don't have access to ${what}. Ask your administrator for an FP&A role.`;
	return (
		<div className={w.empty} role="status">
			<b>No access</b>
			<p className={w.muted}>{text}</p>
		</div>
	);
}

export function Loading({ what = 'Loading…' }: { what?: string }) {
	return (
		<p className={w.muted} aria-live="polite">
			{what}
		</p>
	);
}

/** A status as a coloured dot and its words (audit P10): grey not started, amber in progress or waiting, green done,
    red failed. The colour carries meaning; the words are sentence case. */
export function Status({ value }: { value: string | null | undefined }) {
	if (!value) return null;
	const v = value.toLowerCase();
	const cls =
		/pass|ok\b|approved|published|reviewed|current|done|explained|feasible|submitted|accepted/.test(
			v,
		) && !/not /.test(v)
			? s.statusPass
			: /fail|block|breach|overspent|infeasible|stale|unavailable|rejected/.test(v)
				? s.statusFail
				: /draft|advisory|near|needs|not reviewed|pending|open|simulat|preview|running|progress|returned|due/.test(
							v,
					  )
					? s.statusWarn
					: s.statusInfo;
	const text = value.replace(/_/g, ' ');
	return <span className={cls}>{text.charAt(0).toUpperCase() + text.slice(1)}</span>;
}

/** The engine's own checks, collapsed (audit P8): "✓ 4 integrity checks passed" with an ⓘ that lists them and
    the run's evidence (engine version, input fingerprint). A failed check is said on the face. */
export function IntegrityChecks({
	checks,
	evidence,
}: {
	checks: { name: string; status: string; detail?: string }[];
	evidence?: string[];
}) {
	if (!checks.length) return null;
	const failed = checks.filter((c) => !/pass|ok/i.test(c.status));
	const n = checks.length;
	const face = failed.length
		? `${failed.length} of ${n} integrity check${n === 1 ? '' : 's'} failed`
		: `✓ ${n} integrity check${n === 1 ? '' : 's'} passed`;
	return (
		<details className={s.checks}>
			<summary className={failed.length ? s.statusFail : s.checksOk}>
				{face} <InfoMark />
			</summary>
			<ul className={s.checksList}>
				{checks.map((c) => (
					<li key={c.name}>
						<Status value={/pass|ok/i.test(c.status) ? 'Passed' : 'Failed'} /> {c.name}
						{c.detail ? <span className={s.dim}> · {c.detail}</span> : null}
					</li>
				))}
				{evidence?.length ? (
					<li className={s.dim}>Evidence: {evidence.join(' · ')}</li>
				) : null}
			</ul>
		</details>
	);
}

/** An engine check's id in words ("bs_balances" → "Balance sheet balances"). */
export const checkName = (id: string) =>
	(
		({
			bs_balances: 'Balance sheet balances',
			cash_ties: 'Cash ties to the balance sheet',
			fte_rollforward: 'FTE roll-forward adds up',
			no_closed_period_change: 'No change to closed months',
		}) as Record<string, string>
	)[id] ?? id.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

/** A small "how this is counted" mark: the derivation itself is in the element's tooltip and accessible name. */
export function InfoMark() {
	return (
		<svg className={s.infoMark} viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
			<circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.3" />
			<path d="M8 7.2v4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
			<circle cx="8" cy="4.9" r="0.85" fill="currentColor" />
		</svg>
	);
}

export function KpiStrip({
	tiles,
	money,
	onOpen,
}: {
	tiles: Tile[];
	money: Money;
	onOpen?: (t: Tile) => void;
}) {
	return (
		<div className={s.kpiStrip}>
			{tiles.map((t) => (
				<button
					key={t.id}
					type="button"
					className={s.kpiTile}
					onClick={() => onOpen?.(t)}
					title={`How this is counted: ${t.basis}`}
					aria-label={`${t.label}: ${fmtValue(t.value, t.unit, money)}. How this is counted: ${t.basis}`}
				>
					<span className={s.kpiLabel}>
						<span>{t.label}</span>
						{t.badge ? <span className={s.statusFail}>{t.badge}</span> : null}
						<InfoMark />
					</span>
					<span className={s.kpiValue}>{fmtValue(t.value, t.unit, money)}</span>
					{t.sub ? <span className={s.kpiBasis}>{t.sub}</span> : null}
				</button>
			))}
		</div>
	);
}

export function Card({
	title,
	actions,
	children,
}: {
	title: string;
	actions?: ReactNode;
	children: ReactNode;
}) {
	return (
		<section className={s.card} aria-label={title}>
			<div className={s.cardHead}>
				<h2 className={s.cardTitle}>{title}</h2>
				{actions}
			</div>
			{children}
		</section>
	);
}

const noop = () => () => {};

const FOCUSABLE =
	'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Dialog({
	title,
	sub,
	onClose,
	side = false,
	children,
	label,
}: {
	title: string;
	sub?: ReactNode;
	onClose: () => void;
	/** a wide pop-up (the old side drawer): still centered — cards and tiles open in the middle (CLAUDE.md) */
	side?: boolean;
	children: ReactNode;
	label?: string;
}) {
	const box = useRef<HTMLDivElement>(null);
	const back = useRef<Element | null>(null);
	// rendered on the client only (a portal into document.body), without a state update in an effect
	const mounted = useSyncExternalStore(
		noop,
		() => true,
		() => false,
	);
	useEffect(() => {
		back.current = document.activeElement;
		return () => {
			(back.current as HTMLElement | null)?.focus?.();
		};
	}, []);
	useEffect(() => {
		if (!mounted) return;
		const first = box.current?.querySelector<HTMLElement>(FOCUSABLE);
		first?.focus();
		const onKey = (e: KeyboardEvent) => {
			if (e.key === 'Escape') {
				e.stopPropagation();
				onClose();
			}
			if (e.key === 'Tab' && box.current) {
				const els = [...box.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
				if (!els.length) return;
				const a = els[0];
				const z = els[els.length - 1];
				if (e.shiftKey && document.activeElement === a) {
					e.preventDefault();
					z.focus();
				} else if (!e.shiftKey && document.activeElement === z) {
					e.preventDefault();
					a.focus();
				}
			}
		};
		document.addEventListener('keydown', onKey, true);
		return () => document.removeEventListener('keydown', onKey, true);
	}, [mounted, onClose]);
	if (!mounted) return null;
	return createPortal(
		<div
			className={`${s.scrim} ${side ? s.scrimSide : ''}`}
			onMouseDown={(e) => {
				if (e.target === e.currentTarget) onClose();
			}}
		>
			<div
				ref={box}
				role="dialog"
				aria-modal="true"
				aria-label={label ?? title}
				className={`${s.dialog} ${side ? s.side : ''}`}
			>
				<div className={s.dHead}>
					<div>
						<h2 className={s.dTitle}>{title}</h2>
						{sub ? <div className={s.dSub}>{sub}</div> : null}
					</div>
					<button type="button" className={s.close} onClick={onClose} aria-label="Close">
						×
					</button>
				</div>
				<div className={s.dBody}>{children}</div>
			</div>
		</div>,
		document.body,
	);
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
	return (
		<div className={s.section}>
			<h3 className={s.sectionTitle}>{title}</h3>
			{children}
		</div>
	);
}

/** The reason box every consequential action asks for (spec: actions with a reason, audited). */
export function ReasonField({
	value,
	onChange,
	min = 10,
	label = 'Reason (recorded in the audit trail)',
}: {
	value: string;
	onChange: (v: string) => void;
	min?: number;
	label?: string;
}) {
	return (
		<label className={s.field}>
			<span>
				{label}
				{min > 0 ? ` · at least ${min} characters` : ''}
			</span>
			<textarea
				className={w.textarea}
				value={value}
				onChange={(e) => onChange(e.target.value)}
				rows={3}
				minLength={min}
			/>
		</label>
	);
}

type WorkspaceRow = {
	id: string;
	template_key: string;
	project_id: string | null;
	title: string;
	fiscal_year: number | null;
	created_at?: string;
};

/** The spec's "Link to <workflow>" action: opens the newest workspace of that template you may see (for the fiscal
    year when one is given), or starts the wizard for it when there is none. */
export function WorkspaceLink({
	template,
	name,
	fiscalYear,
	className = s.ink,
}: {
	template: string;
	name: string;
	fiscalYear?: number | null;
	className?: string;
}) {
	const v = useFpa<WorkspaceRow[]>('/fpa/workspaces');
	const match = (v.data ?? [])
		.filter(
			(r) =>
				r.template_key === template &&
				r.project_id &&
				(fiscalYear == null || r.fiscal_year === fiscalYear),
		)
		.sort((a, b) => (b.created_at ?? b.id).localeCompare(a.created_at ?? a.id))[0];
	if (match)
		return (
			<a className={className} href={`/projects/${match.project_id}`} title={match.title}>
				Open {name}
			</a>
		);
	const q = fiscalYear != null ? `&fiscal_year=${fiscalYear}` : '';
	return (
		<a className={className} href={`/projects?new=${template}${q}`}>
			Start {name}
		</a>
	);
}
