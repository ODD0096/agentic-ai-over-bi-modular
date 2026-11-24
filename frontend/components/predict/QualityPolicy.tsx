'use client';

/* The forecast quality policy (Predictive Admin V3, slice 1): the organisation's thresholds, editable on the landing
   screen by an administrator, saved as a new version with a reason. The API validates every value (range, unit, role,
   version); this card only shows and edits what the API returns. New predictions copy the policy; predictions already
   configured or approved keep the criteria they were made with. */

import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/predict/api';
import { showTerm, termKeys } from './Studio';
import styles from './policy.module.css';
import { plainError } from '@/lib/failText';

type Field = {
	key: string;
	default: number;
	min: number;
	max: number;
	unit: string;
	label: string;
};
type Version = { version: number; reason: string; created_by: string; created_at: string };
export type Policy = {
	version: number;
	policy: Record<string, number>;
	created_by: string | null;
	created_at: string | null;
	reason: string | null;
	fields: Field[];
	history: Version[];
	can_edit: boolean;
};

const TERMS = termKeys();

// the six thresholds shown first; the rest sit under Advanced
const SIMPLE = [
	'min_history_periods',
	'min_improvement_vs_baseline',
	'max_abs_bias',
	'max_train_to_rolling_wape_gap_pp',
	'max_top1_attribution_share_pct',
	'max_top2_attribution_share_pct',
];
const HELP: Record<string, string> = {
	min_history_periods:
		'Months of history a target needs to pass screening. The hard minimum of 10 months is enforced separately.',
	min_improvement_vs_baseline:
		'Relative WAPE reduction a model must reach against the best simple baseline (not percentage points).',
	max_abs_bias: 'Largest systematic over- or under-forecast allowed, measured out of sample.',
	max_train_to_rolling_wape_gap_pp:
		'Overfitting: rolling out-of-sample WAPE minus in-sample WAPE, in percentage points. Proposed default.',
	max_top1_attribution_share_pct:
		'Share of predictive contribution from the single largest driver. Predictive attribution, not a causal sensitivity. Proposed default.',
	max_top2_attribution_share_pct:
		'Share of predictive contribution from the two largest drivers together. Not applicable to models without drivers. Proposed default.',
	max_origin_wape_sd_pp:
		'Stability: standard deviation of WAPE across rolling origins, in percentage points. Proposed default.',
	holdout_tolerance: 'How much worse than the best baseline the untouched holdout may be.',
	max_coverage_gap: 'How far the 80% interval may miss its 80% target coverage.',
	drift_psi_warn: 'Population stability index at which monitoring warns.',
	drift_psi_alert: 'Population stability index at which monitoring raises an alert.',
	freshness_days: 'Days after period end by which new data must have arrived.',
};
const SHOWN_AS_PCT = new Set(['fraction']);
const UNIT: Record<string, string> = {
	fraction: '%',
	pct: '%',
	pp: 'pp',
	months: 'months',
	days: 'days',
	psi: 'PSI',
};
// a fraction is edited as a percentage; everything else as stored
const toShown = (f: Field, v: number) =>
	SHOWN_AS_PCT.has(f.unit) ? +(v * 100).toFixed(2) : +v.toFixed(2);
const fromShown = (f: Field, v: number) => (SHOWN_AS_PCT.has(f.unit) ? v / 100 : v);

export function QualityPolicyCard({
	askReason,
	onSaved,
}: {
	askReason: (t: string, o?: { hint?: string; confirm?: string }) => Promise<string>;
	onSaved: (msg: string) => void;
}) {
	const [p, setP] = useState<Policy | null>(null);
	const [draft, setDraft] = useState<Record<string, number>>({});
	const [advanced, setAdvanced] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const load = useCallback(() => {
		api<Policy>('/api/predict/policy')
			.then((x) => {
				setP(x);
				setDraft(x.policy);
				setErr(null);
			})
			.catch((e: Error) => setErr(plainError(e)));
	}, []);
	useEffect(load, [load]);
	if (!p) return err ? <p className={styles.err}>{err}</p> : null;
	const byKey = Object.fromEntries(p.fields.map((f) => [f.key, f]));
	const changed = p.fields.filter((f) => draft[f.key] !== p.policy[f.key]);
	const shown = p.fields.filter((f) => advanced || SIMPLE.includes(f.key));
	const save = async () => {
		try {
			const reason = await askReason('Save the forecast quality policy', {
				hint: `${changed.map((f) => f.label).join(', ')}. Applies to predictions configured from now on.`,
				confirm: 'Save new version',
			});
			setBusy(true);
			await api('/api/predict/policy', {
				method: 'PUT',
				body: { policy: draft, reason, expected_version: p.version },
			});
			onSaved('Policy saved as a new version.');
			load();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setErr((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<section className={styles.card} aria-labelledby="policy-title">
			<div className={styles.head}>
				<div>
					<p className={styles.eyebrow}>Quality policy · organisation defaults</p>
					<h2 id="policy-title" className={styles.title}>
						Set your forecasting thresholds
					</h2>
					<p className={styles.sub}>
						{p.version
							? `Version ${p.version}, saved ${new Date(p.created_at!).toLocaleDateString('en-GB', { dateStyle: 'medium' })}: “${p.reason}”.`
							: 'Product defaults (no version saved yet).'}{' '}
						New predictions start from these values; ones already configured keep their
						own.
					</p>
				</div>
				<div className={styles.actions}>
					<button
						type="button"
						className={styles.ghost}
						aria-expanded={advanced}
						onClick={() => setAdvanced((a) => !a)}
					>
						{advanced ? 'Fewer settings' : 'Advanced policy'}
					</button>
					{p.can_edit && (
						<button
							type="button"
							className={styles.primary}
							disabled={!changed.length || busy}
							onClick={save}
						>
							{busy ? 'Saving…' : 'Save policy'}
						</button>
					)}
				</div>
			</div>
			<div className={styles.grid}>
				{shown.map((f) => (
					<label
						key={f.key}
						htmlFor={`policy-${f.key}`}
						className={draft[f.key] !== p.policy[f.key] ? styles.fieldOn : styles.field}
					>
						<span
							className={styles.label}
							title={`${HELP[f.key]} Allowed ${toShown(f, f.min)}–${toShown(f, f.max)} ${UNIT[f.unit]}.`}
						>
							{f.label}
						</span>
						{TERMS.has(f.key) && (
							<button
								type="button"
								className={styles.what}
								aria-label={`What is ${f.label}?`}
								title="What is this?"
								onClick={(e) => (e.preventDefault(), showTerm(f.key))}
							>
								?
							</button>
						)}
						<span className={styles.valueRow}>
							<input
								className={styles.value}
								type="number"
								inputMode="decimal"
								id={`policy-${f.key}`}
								aria-describedby={`help-${f.key}`}
								disabled={!p.can_edit}
								min={toShown(f, f.min)}
								max={toShown(f, f.max)}
								step={f.unit === 'months' || f.unit === 'days' ? 1 : 0.1}
								value={toShown(f, draft[f.key])}
								onChange={(e) =>
									setDraft({
										...draft,
										[f.key]: fromShown(byKey[f.key], Number(e.target.value)),
									})
								}
							/>
							<span className={styles.unit}>{UNIT[f.unit]}</span>
						</span>
						<span id={`help-${f.key}`} className={styles.help}>
							{HELP[f.key]} Allowed {toShown(f, f.min)}–{toShown(f, f.max)}{' '}
							{UNIT[f.unit]}.
						</span>
					</label>
				))}
			</div>
			{err && <p className={styles.err}>{err}</p>}
			<p className={styles.foot}>
				Overfitting, bias and dependence on one or two drivers are review gates.
				{p.can_edit ? '' : ' Only an administrator can change them.'}
			</p>
			{advanced && p.history.length > 0 && (
				<details className={styles.history}>
					<summary>Earlier versions ({p.history.length})</summary>
					<ul>
						{p.history.map((h) => (
							<li key={h.version}>
								Version {h.version} ·{' '}
								{new Date(h.created_at).toLocaleString('en-GB', {
									dateStyle: 'medium',
									timeStyle: 'short',
								})}{' '}
								· “{h.reason}”
							</li>
						))}
					</ul>
				</details>
			)}
		</section>
	);
}
