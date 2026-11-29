'use client';
/* WS4 · the variance worklist (FF-V-08a): the last closed month's variance cases, entity × P&L line against the
   budget version, read again from the Performance & Variance figures each time the step opens. A case is material when
   it passes the organisation's materiality on both counts (amount and share of budget) and says why; a case whose
   source figures changed after it was explained is marked so, never silently carried onto new figures. */

import { useState } from 'react';
import { call } from './api';
import { BrainBadge, type BrainCertified } from './BrainState';
import { VarianceCase } from './VarianceCase';
import { ErrorBox, useLoad } from './ui';
import styles from './work.module.css';

/** The process template whose steps show the worklist. */
export const WS4_CODE = 'fpa_ws04_variance_commentary';

export type VarianceCase = {
	table: 'fpa_variance_case';
	id: string;
	period: string;
	entity_name: string;
	line: string;
	actual: number | null;
	budget: number | null;
	variance: number | null;
	share_of_budget: number | null;
	material: boolean;
	why_material: string | null;
	comparison_name: string | null;
	state: string;
	revision: number;
	stale: boolean;
	/** whether the variance shown is the Company Brain's certified fact (B-05) */
	brain?: BrainCertified | null;
};
type Worklist = {
	period: string;
	policy: { abs_usd_m: number; pct: number };
	/** entity × P&L lines with a budget, every one tested against the materiality */
	tested: number;
	refreshed: { new: number; revised: number; same: number };
	cases: VarianceCase[];
};

const usd = (v: number | null) =>
	v === null
		? 'n/a'
		: v.toLocaleString('en', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const signed = (v: number | null) =>
	v === null ? 'n/a' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${usd(Math.abs(v))}`;
const STATE: Record<string, string> = {
	open: 'Open',
	explained: 'Explained',
	reviewed: 'Reviewed',
	closed: 'Closed',
};

export function VarianceWorklist() {
	const [n, setN] = useState(0);
	const [open, setOpen] = useState<string | null>(null);
	const { data, error } = useLoad(() => call<Worklist>('/fpa/variance/cases'), [n]);
	if (error) return <ErrorBox error={error} />;
	if (!data) return <p className={styles.muted}>Reading the variance cases…</p>;
	const material = data.cases.filter((c) => c.material);
	const comparison = data.cases[0]?.comparison_name;
	return (
		<section className={styles.stack} aria-label="Variance worklist">
			<p className={styles.h3}>Variance worklist · {data.period}</p>
			<p className={styles.small}>
				{material.length} material of {data.tested} entity × P&amp;L lines tested · against{' '}
				{comparison ?? 'the budget'} · material = above USD {data.policy.abs_usd_m} m{' '}
				<b>and</b> above {data.policy.pct}% of the line&apos;s budget (Admin → Modules) ·
				USD m · the KPI &quot;Material variances&quot; counts the finer driver commentary
				items
			</p>
			{data.cases.length === 0 ? (
				<p className={styles.empty}>No variance above the materiality this month.</p>
			) : (
				<div className={styles.tableWrap}>
					<table className={`${styles.table} ${styles.tableWide}`}>
						<thead>
							<tr>
								<th>Entity · line</th>
								<th>Actual</th>
								<th>Budget</th>
								<th>Variance</th>
								<th>Why</th>
								<th>State</th>
							</tr>
						</thead>
						<tbody>
							{data.cases.map((c) => (
								<tr
									key={c.id}
									title={`${c.table} ${c.id} · revision ${c.revision}`}
								>
									<td data-no-translate>
										<button
											type="button"
											className={styles.linkBtn}
											onClick={() => setOpen(c.id)}
											aria-label={`Open the case ${c.entity_name} · ${c.line}`}
										>
											{c.entity_name} · {c.line}
										</button>
									</td>
									<td>{usd(c.actual)}</td>
									<td>{usd(c.budget)}</td>
									<td>
										<b>{signed(c.variance)}</b>
									</td>
									<td className={styles.small}>
										{c.material
											? c.why_material
											: `no longer material · ${c.why_material}`}
									</td>
									<td>
										{STATE[c.state] ?? c.state}
										{c.revision > 1 ? ` · revision ${c.revision}` : ''}
										{c.stale ? (
											<span className={styles.badge}>
												{' '}
												explained against earlier figures
											</span>
										) : null}
										{c.brain && c.brain.state !== 'NOT_APPROVED' ? (
											<>
												{' '}
												<BrainBadge b={c.brain} />
											</>
										) : null}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
			{open && (
				<VarianceCase
					id={open}
					onClose={() => {
						setOpen(null);
						setN((x) => x + 1);
					}}
				/>
			)}
		</section>
	);
}
