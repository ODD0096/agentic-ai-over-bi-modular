'use client';

/* Prediction opportunities as compact cards: the name, one line of what it predicts, three facts (horizon, measured
   history, risk) and the feasibility. "Details" opens a sheet with the full proposal: definition, source, value,
   risks, measured data and validation method. Configure and Dismiss work from the card and from the sheet. */

import { useEffect, useState } from 'react';
import { monthYear } from '@/components/packs/charts';
import { api } from '@/lib/predict/api';
import styles from './candidates.module.css';

type Pretest = {
	passes: boolean;
	automl?: { state: string; detail: string; origins?: number };
	baseline?: string;
	baseline_wape?: number;
	best?: {
		engine: string;
		wape: number | null;
		holdout_wape: number | null;
		passes: boolean;
		failed: string[];
	} | null;
	models?: {
		engine: string;
		wape: number | null;
		holdout_wape: number | null;
		passes: boolean;
		failed: string[];
	}[];
	horizon?: number;
	note?: string;
};
export const ENGINE_NAMES: Record<string, string> = {
	auto_ets: 'AutoETS',
	auto_arima: 'AutoARIMA',
	auto_theta: 'AutoTheta',
	gbm_lags: 'Gradient boosting',
	autogluon: 'AutoGluon (AutoML)',
	naive: 'last month',
	seasonal_naive: 'same month last year',
};
// AutoGluon's state in the pre-test (engines.automl_state and discovery.pretest)
export const AUTOML_STATE: Record<string, string> = {
	tested: 'Tested',
	ready: 'Ready',
	off: 'Switched off',
	not_configured: 'Not configured',
	unreachable: 'Worker not reachable',
	too_short: 'Too little history',
	timeout: 'Time budget exceeded',
	failed: 'Failed',
};
const pc = (v: number | null | undefined) =>
	typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : '—';

export type CandidateLike = {
	id: number;
	kind: 'forecast' | 'classification';
	name: string;
	business_definition: string;
	target: Record<string, unknown> & { table: string };
	proposal: Record<string, unknown> & {
		business_value?: string;
		risk_class?: string;
		risks?: string;
		horizon_months?: number;
		use?: string;
		validation_method?: string;
	};
	feasibility: Record<string, unknown>;
	feasibility_status: string;
	discovered_at: string;
};

const FEAS: Record<string, [string, string]> = {
	feasible: ['Feasible', 'ok'],
	below_criteria: ['Below criteria', 'warn'],
	below_screening_rule: ['Short history', 'warn'],
	insufficient: ['Insufficient', 'bad'],
	rejected: ['Rejected', 'bad'],
};

function measured(c: CandidateLike): string {
	const f = c.feasibility;
	if ('rejected' in f) return 'Not usable';
	if (c.kind === 'forecast') return `${f.periods} months`;
	return `${f.entities} entities`;
}

export function CandidateGrid({
	cands,
	canAct,
	onConfigure,
	onDismiss,
}: {
	cands: CandidateLike[];
	canAct: boolean;
	onConfigure: (c: CandidateLike) => void;
	onDismiss: (c: CandidateLike) => void;
}) {
	return (
		<>
			<ul className={styles.grid} aria-label="Prediction opportunities">
				{cands.map((c) => {
					const [fl, ft] = FEAS[c.feasibility_status] ?? [c.feasibility_status, 'warn'];
					const trainable =
						c.kind === 'forecast' &&
						!['insufficient', 'rejected'].includes(c.feasibility_status);
					return (
						<li key={c.id} className={styles.card} aria-label={c.name}>
							{canAct && trainable && (
								// the whole card opens 02 Configure, as in the reference (no details pop-up)
								<button
									type="button"
									className={styles.hit}
									onClick={() => onConfigure(c)}
									aria-label={`Configure: ${c.name}`}
								/>
							)}
							<div className={styles.head}>
								<span className={styles.kind}>
									{c.kind === 'forecast' ? 'Forecast' : 'Classification'}
								</span>
								<span className={`${styles.pill} ${styles[`pill_${ft}`]}`}>
									{fl}
								</span>
							</div>
							<h3 className={styles.title}>{c.name}</h3>
							<p className={styles.summary}>{c.business_definition}</p>
							<PretestLine c={c} />
							{c.kind === 'forecast' && (
								<HistoryLine id={c.id} horizon={c.proposal.horizon_months} />
							)}
							<div className={styles.facts}>
								<span>
									<small>Horizon</small>
									{c.proposal.horizon_months ?? '—'} mo
								</span>
								<span>
									<small>History</small>
									{measured(c)}
								</span>
								<span>
									<small>Risk</small>
									<em
										className={
											styles[`risk_${c.proposal.risk_class ?? 'medium'}`]
										}
									>
										{c.proposal.risk_class ?? '—'}
									</em>
								</span>
							</div>
							<div className={styles.actions}>
								<button
									type="button"
									className={styles.primary}
									disabled={!canAct || !trainable}
									title={
										c.kind !== 'forecast'
											? 'Classification targets are trainable in the next release'
											: undefined
									}
									onClick={() => onConfigure(c)}
								>
									Configure →
								</button>
								{/* an opportunity that cannot be configured is dismissed here; the others in Configure */}
								{canAct && !trainable && (
									<button
										type="button"
										className={styles.ghost}
										onClick={() => onDismiss(c)}
									>
										Dismiss
									</button>
								)}
							</div>
						</li>
					);
				})}
			</ul>
		</>
	);
}

type History = { periods: string[]; values: (number | null)[]; total_periods: number };

/** The measured monthly history of a forecast candidate as a small line (API: the scan's target series, last 36
    months). A missing month breaks the line; no value is drawn that was not measured. */
function HistoryLine({ id, horizon }: { id: number; horizon?: number }) {
	const [h, setH] = useState<History | null>(null);
	useEffect(() => {
		let live = true;
		api<History>(`/api/predict/candidates/${id}/history`)
			.then((d) => live && setH(d))
			.catch(() => undefined);
		return () => {
			live = false;
		};
	}, [id]);
	const vals = h?.values ?? [];
	const nums = vals.filter((v): v is number => v !== null);
	if (!h || nums.length < 2) return null;
	const lo = Math.min(...nums);
	const span = Math.max(...nums) - lo || 1;
	const W = 100;
	const H = 24;
	const x = (i: number) => (i / Math.max(vals.length - 1, 1)) * W;
	const y = (v: number) => H - 2 - ((v - lo) / span) * (H - 4);
	// one path, broken where a month is missing
	const d = vals
		.map((v, i) =>
			v === null
				? ''
				: `${i === 0 || vals[i - 1] === null ? 'M' : 'L'}${x(i).toFixed(2)},${y(v).toFixed(2)}`,
		)
		.join('');
	return (
		<figure className={styles.history}>
			<svg
				viewBox={`0 0 ${W} ${H}`}
				preserveAspectRatio="none"
				role="img"
				aria-label={`Monthly history from ${monthYear(h.periods[0])} to ${monthYear(h.periods[h.periods.length - 1])}`}
			>
				<path d={d} vectorEffect="non-scaling-stroke" />
			</svg>
			<figcaption>
				{h.total_periods} months history
				{horizon ? ` · ${horizon}-month horizon` : ''}
			</figcaption>
		</figure>
	);
}

export function PretestLine({ c }: { c: CandidateLike }) {
	const pt = c.feasibility.pretest as Pretest | undefined;
	const rec =
		typeof c.feasibility.recommendation === 'string' ? c.feasibility.recommendation : null;
	if (pt?.best)
		return (
			<p className={`${styles.pretest} ${pt.passes ? styles.pretestOk : styles.pretestWarn}`}>
				{pt.passes ? '✓' : '!'} {ENGINE_NAMES[pt.best.engine] ?? pt.best.engine}{' '}
				{pc(pt.best.wape)} vs {pc(pt.baseline_wape)} baseline
				{pt.passes ? ' · meets the criteria' : ' · below the criteria'}
			</p>
		);
	if (rec && c.feasibility_status !== 'feasible')
		return <p className={`${styles.pretest} ${styles.pretestWarn}`}>{rec}</p>;
	return null;
}
