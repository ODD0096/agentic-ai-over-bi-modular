'use client';

/* 02 Configure in the studio, as in the reference: the selected prediction's business setup (prediction, unit, owner,
   horizon, purpose), its quality criteria as tiles (from the specification, with the policy version it started from),
   its target and drivers, and on the right the forecast profile and the one accountable owner. Read only: a
   specification is made in the deployment wizard and approved by an administrator (header action). */

import { prettySource } from '@/lib/predict/format';
import styles from './setup.module.css';

type Spec = {
	id: number;
	name: string;
	status: string;
	config: Record<string, unknown>;
};

const pct = (v: unknown, d = 0) => (typeof v === 'number' ? `${(v * 100).toFixed(d)}%` : '—');
const num = (v: unknown, unit: string) => (typeof v === 'number' ? `${v}${unit}` : '—');

// the criteria a specification carries, in the order of the policy card
const CRITERIA: [string, string, (v: unknown) => string][] = [
	['min_improvement_vs_baseline', 'Baseline improvement', (v) => `≥ ${pct(v)}`],
	['max_abs_bias', 'Maximum absolute bias', (v) => `≤ ${pct(v)}`],
	['holdout_tolerance', 'Holdout tolerance', (v) => `≤ +${pct(v)}`],
	['max_coverage_gap', '80% coverage gap', (v) => `± ${pct(v)}`],
	['max_train_to_rolling_wape_gap_pp', 'Overfitting gap', (v) => `≤ ${num(v, ' pp')}`],
	['max_origin_wape_sd_pp', 'Origin stability', (v) => `≤ ${num(v, ' pp')}`],
	['max_top1_attribution_share_pct', 'Max top-1 dependence', (v) => `≤ ${num(v, '%')}`],
	['max_top2_attribution_share_pct', 'Max top-2 dependence', (v) => `≤ ${num(v, '%')}`],
];

export function BusinessSetup({
	spec,
	ownerName,
	historyMonths,
}: {
	spec: Spec;
	/** the business owner by name, never by e-mail */
	ownerName: string | null;
	/** months of history in the newest experiment's dataset; null before the first experiment */
	historyMonths: number | null;
}) {
	const c = spec.config;
	const target = (c.target ?? {}) as Record<string, unknown>;
	const acc = (c.acceptance ?? {}) as Record<string, unknown>;
	const prov = (c.policy ?? {}) as {
		policy_version?: number;
		looser_than_policy?: Record<string, unknown>;
	};
	const looser = Object.keys(prov.looser_than_policy ?? {});
	const drivers = (c.drivers ?? []) as {
		label?: string;
		table?: string;
		measure_column?: string;
	}[];
	const approved = spec.status === 'approved';
	return (
		<div className={styles.grid}>
			<div className={styles.main}>
				<section className={styles.card} aria-label="Business setup">
					<header className={styles.head}>
						<div>
							<h3 className={styles.title}>01 — Business setup</h3>
							<p className={styles.sub}>
								Who benefits from this forecast and who is responsible for its use?
							</p>
						</div>
						<span className={approved ? styles.ok : styles.warn}>
							{approved ? 'Specification approved' : 'Waiting for approval'}
						</span>
					</header>
					<dl className={styles.fields}>
						<div>
							<dt>Prediction</dt>
							<dd>{spec.name}</dd>
						</div>
						<div>
							<dt>Business unit</dt>
							<dd>{String(c.business_unit ?? 'Company-wide')}</dd>
						</div>
						<div>
							<dt>Business owner</dt>
							<dd>{ownerName ?? 'Not named'}</dd>
							<span className={styles.hint}>
								Accountable for purpose, suitability and ongoing review
							</span>
						</div>
						<div>
							<dt>Forecast horizon</dt>
							<dd>{num(c.horizon_months, ' months')}</dd>
							<span className={styles.hint}>
								Only what the history can be tested on
							</span>
						</div>
						<div className={styles.wide}>
							<dt>Business purpose</dt>
							<dd>{String(c.purpose ?? '—')}</dd>
						</div>
					</dl>
				</section>
				<section className={styles.card} aria-label="Forecast quality policy">
					<header className={styles.head}>
						<div>
							<h3 className={styles.title}>02 — Forecast quality policy</h3>
							<p className={styles.sub}>
								{prov.policy_version
									? `Started from the organisation's policy, version ${prov.policy_version}.`
									: 'The criteria this specification was approved with.'}
								{looser.length
									? ' Looser than the policy, with a recorded reason: marked below.'
									: ''}
							</p>
						</div>
					</header>
					<div className={styles.tiles}>
						{CRITERIA.filter(([k]) => typeof acc[k] === 'number').map(
							([k, label, show]) => (
								<div
									key={k}
									className={looser.includes(k) ? styles.tileLoose : styles.tile}
								>
									<span className={styles.tileLabel}>{label}</span>
									<strong className={styles.tileValue}>{show(acc[k])}</strong>
									{looser.includes(k) && (
										<span className={styles.tileNote}>
											looser than the policy
										</span>
									)}
								</div>
							),
						)}
					</div>
				</section>
				<section className={styles.card} aria-label="Target and drivers">
					<header className={styles.head}>
						<div>
							<h3 className={styles.title}>03 — Target and drivers</h3>
							<p className={styles.sub}>
								What is forecast, and which inputs the driver model may use.
							</p>
						</div>
					</header>
					<dl className={styles.fields}>
						<div className={styles.wide}>
							<dt>Target</dt>
							<dd title={`${String(target.table)}.${String(target.measure_column)}`}>
								{prettySource(target.table, target.measure_column)}
								{target.unit ? ` · ${String(target.unit)}` : ''}
							</dd>
						</div>
						<div className={styles.wide}>
							<dt>Drivers</dt>
							<dd>
								{drivers.length
									? drivers
											.map(
												(d) =>
													d.label ??
													prettySource(d.table, d.measure_column),
											)
											.join(' · ')
									: 'None: the models use the series’ own history'}
							</dd>
						</div>
					</dl>
				</section>
			</div>
			<aside className={styles.side}>
				<section className={styles.profile} aria-label="Forecast profile">
					<p className={styles.eyebrow}>Forecast profile</p>
					<h3 className={styles.profileName}>{spec.name}</h3>
					<strong className={styles.big}>{historyMonths ?? '—'}</strong>
					<span className={styles.sub}>
						{historyMonths === null
							? 'months of history: measured at the first experiment'
							: 'months of history'}
					</span>
					<dl className={styles.facts}>
						<div>
							<dt>Horizon</dt>
							<dd>{num(c.horizon_months, ' months')}</dd>
						</div>
						<div>
							<dt>Approval tier</dt>
							<dd>{num(c.approval_tier, '')}</dd>
						</div>
						<div>
							<dt>Retraining</dt>
							<dd>
								{String(c.retraining ?? '—').replace(/_/g, ' ')}, never promoted
								automatically
							</dd>
						</div>
					</dl>
				</section>
				<section className={styles.card} aria-label="Business owner">
					<h3 className={styles.ownerTitle}>One owner. Clear accountability.</h3>
					<p className={styles.sub}>
						The business owner signs off the forecast’s suitability and receives its
						alerts; they never tune the algorithms, and cannot be the specification’s
						author.
					</p>
					<span className={ownerName ? styles.ok : styles.warn}>
						{ownerName ? `Owner: ${ownerName}` : 'Owner required'}
					</span>
				</section>
			</aside>
		</div>
	);
}
