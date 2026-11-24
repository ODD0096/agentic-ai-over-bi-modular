'use client';

/* A widget's status, said truthfully and calmly: plain text with an ⓘ for the reason (never a red box, never a zero,
   never a green "ok" when there is nothing). The value class of every series is said in words, so an actual, an
   approved budget, a draft, a simulation and an official forecast are never confused. */

import { Info } from '@/components/work/InsightCards';
import type { DataStatus, ValueClass, WidgetResult } from '@/types/widgets';
import styles from './widgets.module.css';

export const STATUS_TEXT: Record<DataStatus, string> = {
	READY: 'Up to date',
	QUALIFIED: 'Shown with notes',
	NOT_READY: 'Not ready yet',
	STALE: 'Data may be out of date',
	ERROR: 'Could not be computed just now',
	ACCESS_DENIED: 'Not available to you',
	EMPTY: 'Nothing in your scope',
};

export const VALUE_CLASS_TEXT: Record<ValueClass, string> = {
	ACTUAL: 'Actual',
	APPROVED_BUDGET: 'Approved budget',
	APPROVED_TARGET: 'Approved target (G1)',
	OFFICIAL_FORECAST: 'Official forecast',
	DRAFT: 'Draft',
	SIMULATION: 'Simulation',
	CALCULATED: 'Calculated',
	AI_EXPLANATION: 'AI explanation',
};

export const hasFigures = (r: WidgetResult | null | undefined): boolean =>
	!!r && (r.data_status === 'READY' || r.data_status === 'QUALIFIED');

const monthLabel = (p: string | null) => {
	if (!p) return null;
	const d = new Date(`${p.slice(0, 7)}-01T00:00:00Z`);
	return Number.isNaN(d.getTime())
		? p
		: d.toLocaleDateString('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' });
};

/** "Not ready yet ⓘ" — the reason behind the ⓘ. */
export function WidgetStatus({
	result,
	expanded = false,
}: {
	result: WidgetResult;
	/** in a pop-up the reason is said in full under the status; on a card it waits behind the ⓘ */
	expanded?: boolean;
}) {
	const why =
		result.reason ??
		(result.data_status === 'QUALIFIED'
			? [
					...result.limitations,
					...result.control_status.findings.map((f) => String(f.detail ?? f.code)),
				].join(' ')
			: '');
	if (expanded && why && !hasFigures(result))
		return (
			<div role="status">
				<p className={styles.status}>{STATUS_TEXT[result.data_status]}</p>
				<p className={styles.reason}>{why}</p>
			</div>
		);
	return (
		<p className={styles.status} role="status">
			<span>{STATUS_TEXT[result.data_status]}</span>
			{why ? <Info text={why} label="Why" /> : null}
		</p>
	);
}

/** One quiet line: what the figures are (value classes in words) and up to when actuals are closed. */
export function WidgetBasis({ result }: { result: WidgetResult }) {
	const classes = Array.from(
		new Set(
			(result.series.length
				? result.series.map((s) => s.value_class)
				: [result.value_class]
			).filter((v): v is ValueClass => !!v),
		),
	);
	const cutoff = monthLabel(result.actuals_cutoff);
	const parts = [
		classes.map((c) => VALUE_CLASS_TEXT[c]).join(' · '),
		cutoff ? `actuals to ${cutoff}` : null,
	].filter(Boolean);
	if (!parts.length) return null;
	return <p className={styles.basis}>{parts.join(' · ')}</p>;
}
