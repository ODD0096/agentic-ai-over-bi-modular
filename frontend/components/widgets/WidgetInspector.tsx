'use client';

/* The common widget inspector (Step 02 §9.2): a centered glass pop-up (CLAUDE.md "Cards and tiles open in the middle",
   never a side drawer), built from the same glass panel as the Analyse pop-up. Header: what it answers; body: the same
   result expanded (not a second query), the figures' basis as chips, and the evidence — definition, metric versions,
   cutoff, sources, value classes, checks and limits. Actions only when the caller allows them. */

import { useEffect, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import type { WidgetResult, WidgetSummary } from '@/types/widgets';
import { WidgetRenderer } from './WidgetRenderer';
import { STATUS_TEXT, VALUE_CLASS_TEXT, hasFigures } from './WidgetStatus';
import styles from './widgets.module.css';

/** A registered metric's key as a name ("net_debt" → "Net debt", "ebitda_margin" → "EBITDA margin"). */
const metricName = (k: string) => {
	const t = k
		.replace(/_/g, ' ')
		.replace(/\b(ebitda|ebit|capex|opex)\b/gi, (w) => w.toUpperCase());
	return t.charAt(0).toUpperCase() + t.slice(1);
};

export type InspectorAction = { label: string; onClick: () => void; disabled?: boolean };

const scopeText = (s: Record<string, unknown>) => {
	if (!s || !Object.keys(s).length) return 'Your scope';
	const narrowed = [s.entity, s.unit].filter((v) => v && v !== 'all').join(' · ');
	const base = s.all ? 'Group' : 'Your FP&A scope';
	return narrowed ? `${base} · ${narrowed}` : base;
};

export function WidgetInspector({
	definition,
	result,
	loading,
	controls,
	actions = [],
	note,
	footer,
	extra,
	onClose,
}: {
	definition: WidgetSummary;
	result: WidgetResult | null;
	loading?: boolean;
	/** the supported filters (selects), above the result */
	controls?: ReactNode;
	/** the first one is the primary action (the pop-up's one use of the accent) */
	actions?: InspectorAction[];
	/** a short message after an action (saved, added …) */
	note?: string | null;
	/** e.g. the dashboard picker, under the actions */
	footer?: ReactNode;
	/** a definition's own inspector body across the full width under the result (e.g. the Scenario Inspector) */
	extra?: ReactNode;
	onClose: () => void;
}) {
	useEffect(() => {
		const key = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', key);
		return () => window.removeEventListener('keydown', key);
	}, [onClose]);
	const r = result;
	const classes = r
		? Array.from(new Set(r.series.map((s) => s.value_class).filter(Boolean)))
		: [];
	const chips: { label: string; value: string }[] = r
		? [
				{ label: 'Status', value: STATUS_TEXT[r.data_status] },
				...(classes.length
					? [
							{
								label: 'Shows',
								value: classes.map((c) => VALUE_CLASS_TEXT[c!]).join(', '),
							},
						]
					: []),
				...(r.actuals_cutoff ? [{ label: 'Actuals to', value: r.actuals_cutoff }] : []),
				...(r.currency ? [{ label: 'Currency', value: r.currency }] : []),
				{ label: 'Scope', value: scopeText(r.resolved_scope) },
			]
		: [];
	const metrics = r ? Object.entries(r.metric_versions) : [];
	const sources = r ? r.evidence_refs.filter((e) => e.kind === 'source') : [];
	const defs = r
		? r.evidence_refs.filter((e) => e.kind === 'definition' || e.kind === 'metric')
		: [];
	const checks = r
		? [...r.control_status.findings.map((f) => String(f.detail ?? f.code)), ...r.limitations]
		: [];
	return createPortal(
		<div className={`${E.portalRoot} ${E.glassLook}`}>
			<div className={E.overlay} onClick={onClose}>
				<div
					className={E.modal}
					role="dialog"
					aria-modal="true"
					aria-label={definition.display_name}
					onClick={(e) => e.stopPropagation()}
				>
					<button type="button" className={E.close} onClick={onClose} aria-label="Close">
						×
					</button>
					<p className={E.modalEyebrow} data-no-translate>
						{definition.logical_id} · revision{' '}
						{r?.resolved_definition_revision ?? definition.revision}
						{r?.lifecycle && r.lifecycle !== 'published' ? ` · ${r.lifecycle}` : ''}
					</p>
					<h2 className={E.modalTitle}>{definition.display_name}</h2>
					<div className={E.headline}>
						<p>{definition.business_question}</p>
					</div>
					{controls ? <div className={styles.controls}>{controls}</div> : null}
					<div className={E.modalGrid}>
						<div className={E.modalLeft}>
							<div className={`${E.modalChart} ${styles.inspectorChart}`}>
								{loading && !r ? (
									<p className={styles.status}>Reading the figures…</p>
								) : r ? (
									<WidgetRenderer result={r} mode="expanded" />
								) : null}
							</div>
							{chips.length ? (
								<div className={E.modalKpis} data-no-translate>
									{chips.map((c) => (
										<div key={c.label}>
											<span>{c.label}</span>
											<b>{c.value}</b>
										</div>
									))}
								</div>
							) : null}
						</div>
						<div className={E.modalCol}>
							<h3 className={E.modalH}>How it is made</h3>
							<p className={styles.inspectorText}>{definition.description}</p>
							{defs.length || metrics.length ? (
								<>
									<h4 className={styles.inspectorH}>Definitions</h4>
									<ul className={styles.inspectorList}>
										{defs.map((d) => (
											<li key={d.ref}>
												<b>{d.label ?? d.ref}</b>
												{d.text ? ` — ${d.text}` : ''}
												{typeof d.difference === 'number'
													? ` · registry check: difference ${d.difference}`
													: ''}
											</li>
										))}
										{metrics.map(([m, v]) => (
											<li key={m}>
												Registered metric <b>{metricName(m)}</b>, version{' '}
												{v}
											</li>
										))}
									</ul>
								</>
							) : null}
							{sources.length ? (
								<>
									<h4 className={styles.inspectorH}>Sources</h4>
									<ul className={styles.inspectorList}>
										{sources.map((s) => (
											<li key={s.ref} title={s.ref}>
												{s.label ?? s.ref}
											</li>
										))}
									</ul>
								</>
							) : null}
							{checks.length ? (
								<>
									<h4 className={styles.inspectorH}>Checks and limits</h4>
									<ul className={styles.inspectorList}>
										{checks.map((c) => (
											<li key={c}>{c}</li>
										))}
									</ul>
								</>
							) : null}
							{r && hasFigures(r) ? (
								<p className={styles.inspectorMeta} data-no-translate>
									Result {r.result_hash.slice(0, 12)} ·{' '}
									{r.provenance_tier ?? 'provenance not stated'}
									{r.served_from_cache ? ' · from the cache' : ''}
								</p>
							) : null}
							{actions.length ? (
								<div className={styles.inspectorActions}>
									{actions.map((a, i) => (
										<button
											key={a.label}
											type="button"
											className={i === 0 ? E.limeBtn : E.ghostBtn}
											onClick={a.onClick}
											disabled={a.disabled}
										>
											{a.label}
										</button>
									))}
								</div>
							) : null}
							{note ? (
								<p className={styles.inspectorNote} role="status">
									{note}
								</p>
							) : null}
							{footer}
						</div>
					</div>
					{extra}
				</div>
			</div>
		</div>,
		document.body,
	);
}
