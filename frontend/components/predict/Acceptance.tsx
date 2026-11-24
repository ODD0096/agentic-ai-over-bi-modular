'use client';

/* The acceptance criteria of a model version, one dropdown each: what is required, what the backtests found, why it
   is (not) met, and, for an administrator, an override with a written reason. An override never skips validation,
   sign-off or approval; it is recorded with the person and the reason and shown to everyone who reviews the model. */

import { useState } from 'react';
import { fmtDate } from '@/components/packs/charts';
import styles from './insights.module.css';
import base from './predict.module.css';

export type Criterion = {
	criterion: string;
	required: number | null;
	observed: number | null;
	pass: boolean;
	overridden?: { by: string; reason: string; at: string } | null;
};

const pct = (v: number | null | undefined) =>
	typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : '—';
const kindOf = (c: string) =>
	/covers/i.test(c)
		? 'coverage'
		: /bias/i.test(c)
			? 'bias'
			: /holdout/i.test(c)
				? 'holdout'
				: 'improve';

/** Plain words: what was needed, what was found, and by how much it misses. */
export function explain(c: Criterion): {
	need: string;
	found: string;
	why: string;
	gap: number | null;
} {
	const k = kindOf(c.criterion);
	const o = c.observed;
	const r = c.required;
	if (o === null || r === null)
		return {
			need: r === null ? 'No baseline to compare with' : `Required ${pct(r)}`,
			found: o === null ? 'Not measured (no backtest result)' : pct(o),
			why: 'The criterion cannot be checked because a value is missing.',
			gap: null,
		};
	if (k === 'coverage') {
		const gapAllowed = Number((c.criterion.match(/±\s*([\d.]+)%/) ?? [])[1] ?? 15) / 100;
		const lo = r - gapAllowed;
		const hi = r + gapAllowed;
		const off = o < lo ? lo - o : o > hi ? o - hi : 0;
		return {
			need: `80% interval holds in ${pct(lo)} – ${pct(hi)} of backtest months`,
			found: `It held in ${pct(o)}`,
			why: c.pass
				? 'The interval is about as wide as it should be.'
				: o < lo
					? `The interval is too narrow: outcomes fell outside it too often (${pct(off)} below the band). Intervals would understate the risk.`
					: `The interval is too wide (${pct(off)} above the band): it says little about the likely outcome.`,
			gap: off,
		};
	}
	if (k === 'bias') {
		return {
			need: `Average error at most ±${pct(r)} of actuals`,
			found: `Average error ${o >= 0 ? '+' : ''}${pct(o)} (${o >= 0 ? 'over' : 'under'}-forecasting)`,
			why: c.pass
				? 'Errors roughly cancel out over time.'
				: `The model ${o >= 0 ? 'over' : 'under'}-forecasts systematically by ${pct(Math.abs(o) - r)} more than allowed.`,
			gap: Math.max(0, Math.abs(o) - r),
		};
	}
	return {
		need:
			k === 'holdout'
				? `Holdout WAPE no worse than the best baseline's ${pct(r)}`
				: `Rolling WAPE at most ${pct(r)} (best baseline minus the required improvement)`,
		found: `${k === 'holdout' ? 'Holdout' : 'Rolling'} WAPE ${pct(o)}`,
		why: c.pass
			? 'The model beats the simple baseline by enough.'
			: `The error is ${pct(o - r)} too high: ${k === 'holdout' ? 'on the months kept aside, the baseline was as good or better' : 'a simple baseline is nearly as good, so the model adds too little'}.`,
		gap: Math.max(0, o - r),
	};
}

export function AcceptanceList({
	criteria,
	canOverride,
	locked,
	onOverride,
	who,
}: {
	criteria: Criterion[];
	canOverride: boolean;
	locked?: boolean;
	onOverride?: (criterion: string, reason: string) => Promise<void>;
	who?: (id?: string) => string;
}) {
	return (
		<ul className={styles.criteria} aria-label="Acceptance criteria">
			{criteria.map((c) => (
				<CriterionRow
					key={c.criterion}
					c={c}
					canOverride={canOverride && !locked}
					onOverride={onOverride}
					who={who}
				/>
			))}
		</ul>
	);
}

function CriterionRow({
	c,
	canOverride,
	onOverride,
	who,
}: {
	c: Criterion;
	canOverride: boolean;
	onOverride?: (criterion: string, reason: string) => Promise<void>;
	who?: (id?: string) => string;
}) {
	const [reason, setReason] = useState('');
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const e = explain(c);
	const state = c.pass ? 'met' : c.overridden ? 'overridden' : 'not met';
	return (
		<li>
			<details className={styles.criterion}>
				<summary>
					<span>{c.criterion}</span>
					<span
						className={`${base.chip} ${base[`chip_${c.pass ? 'pass' : c.overridden ? 'warn' : 'fail'}`]}`}
					>
						{state}
					</span>
				</summary>
				<div className={styles.criterionBody}>
					<div>
						<b>Needed:</b> {e.need}
					</div>
					<div>
						<b>Found:</b> {e.found}
					</div>
					<div>
						<b>{c.pass ? 'Why it is met' : 'Why it is not met'}:</b> {e.why}
					</div>
					{c.overridden && (
						<div className={base.warnBox}>
							Overridden by {who ? who(c.overridden.by) : c.overridden.by},{' '}
							{fmtDate(c.overridden.at)}: “{c.overridden.reason}”. Validation,
							sign-off and approval still apply.
						</div>
					)}
					{!c.pass && !c.overridden && canOverride && onOverride && (
						<div className={styles.criterionBody} style={{ padding: 0 }}>
							<label className={styles.muted}>
								Override as administrator (reason required, recorded in the audit
								trail)
								<textarea
									className={styles.textarea}
									style={{ minHeight: 64, marginTop: 4 }}
									value={reason}
									aria-label={`Reason to override: ${c.criterion}`}
									onChange={(x) => setReason(x.target.value)}
								/>
							</label>
							{err && (
								<span className={styles.muted} style={{ color: 'var(--ff-bad-text)' }}>
									{err}
								</span>
							)}
							<div className={styles.row}>
								<button
									type="button"
									className={base.btnDanger}
									disabled={reason.trim().length < 8 || busy}
									onClick={async () => {
										setBusy(true);
										setErr(null);
										try {
											await onOverride(c.criterion, reason.trim());
											setReason('');
										} catch (x) {
											setErr((x as Error).message);
										} finally {
											setBusy(false);
										}
									}}
								>
									Override this criterion
								</button>
								<span className={styles.hint}>
									The approver still decides; the override is shown on the
									passport.
								</span>
							</div>
						</div>
					)}
				</div>
			</details>
		</li>
	);
}

export function acceptanceSummary(criteria: Criterion[] | undefined | null): string {
	if (!criteria?.length) return 'not checked';
	const failed = criteria.filter((c) => !c.pass && !c.overridden).length;
	const over = criteria.filter((c) => !c.pass && c.overridden).length;
	if (!failed && !over) return 'every criterion met';
	if (!failed) return `met with ${over} override${over > 1 ? 's' : ''}`;
	return `${failed} of ${criteria.length} not met`;
}
