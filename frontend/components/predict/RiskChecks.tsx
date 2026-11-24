'use client';

/* Predictive Admin V3, slice 2: "Could this model mislead?" — the model risk checks of one version (overfitting,
   origin stability, bias by segment, top-1/top-2 dependence, leakage), each with its measured value, the policy limit,
   how it was measured and a status. Every value comes from the API (risk.py); nothing is computed here. */

import { useState, type ReactNode } from 'react';
import styles from './risk.module.css';

export type RiskCheck = {
	check: string;
	label: string;
	value: number | null;
	unit?: string;
	limit: number | null;
	status: 'pass' | 'review' | 'not_measured' | 'na';
	detail: string;
	basis?: string;
	segments?: { segment: string; kind: string; n: number; bias: number | null }[];
};

export type RiskModel = {
	id: number;
	version_label: string;
	engine: string;
	is_baseline?: boolean;
	risk?: RiskCheck[];
	risk_recorded?: boolean;
};

const STATUS: Record<RiskCheck['status'], string> = {
	pass: 'Within policy',
	review: 'Needs review',
	not_measured: 'Not measured',
	na: 'N/A',
};

const fmt = (v: number | null, unit?: string): string => {
	if (v === null || v === undefined) return '—';
	if (unit === 'share') return `${(v * 100).toFixed(1)}%`;
	if (unit === '%') return `${v.toFixed(0)}%`;
	if (unit === 'pp') return `${v.toFixed(1)} pp`;
	if (unit === 'origins') return `${v}`;
	return String(v);
};

const limitText = (c: RiskCheck): string =>
	c.limit === null || c.limit === undefined
		? 'No data from after the origin'
		: `Limit ≤ ${fmt(c.limit, c.unit)}`;

/** How many checks of a version need review: the table's Risk column. */
export const reviewCount = (m: RiskModel): number =>
	(m.risk ?? []).filter((c) => c.status === 'review').length;

export function RiskChecks({
	models,
	engineName,
	after,
}: {
	models: RiskModel[];
	engineName: (engine: string) => string;
	/** rendered below the checks for the candidate that is picked (the driver lineage) */
	after?: (m: RiskModel) => ReactNode;
}) {
	const candidates = models.filter((m) => !m.is_baseline && (m.risk?.length ?? 0) > 0);
	const [sel, setSel] = useState<number | null>(null);
	const [openSeg, setOpenSeg] = useState(false);
	if (!candidates.length) return null;
	const m = candidates.find((c) => c.id === sel) ?? candidates[0];
	const checks = m.risk ?? [];
	return (
		<>
			<section className={styles.panel} aria-label="Could this model mislead?">
				<header className={styles.head}>
					<div>
						<p className={styles.eyebrow}>Robustness & model risk</p>
						<h3 className={styles.title}>Could this model mislead?</h3>
						<p className={styles.sub}>
							Measured on out-of-sample backtests against the quality policy. A check
							that needs review fails its acceptance criterion; only an administrator
							can override it, with a reason.
						</p>
					</div>
					<div className={styles.pick} role="group" aria-label="Candidate model">
						{candidates.map((c) => (
							<button
								key={c.id}
								type="button"
								className={c.id === m.id ? styles.pickOn : styles.pickItem}
								aria-pressed={c.id === m.id}
								onClick={() => (setSel(c.id), setOpenSeg(false))}
							>
								{engineName(c.engine)}{' '}
								<span className={styles.ver}>{c.version_label}</span>
								{reviewCount(c) > 0 && (
									<span
										className={styles.count}
										aria-label={`${reviewCount(c)} to review`}
									>
										{reviewCount(c)}
									</span>
								)}
							</button>
						))}
					</div>
				</header>
				{m.risk_recorded === false && (
					<p className={styles.note}>
						This version was trained before these checks existed: they are measured now
						from its stored backtests and are not part of its acceptance. Run the
						experiment again to record them.
					</p>
				)}
				<div className={styles.grid}>
					{checks.map((c) => (
						<article
							key={c.check}
							className={`${styles.card} ${styles[`s_${c.status}`]}`}
						>
							<div className={styles.cardHead}>
								<span className={styles.label}>{c.label}</span>
								<span className={`${styles.chip} ${styles[`c_${c.status}`]}`}>
									{STATUS[c.status]}
								</span>
							</div>
							<strong className={styles.value}>
								{c.check === 'leakage' && c.value !== null
									? `${c.value} origins`
									: fmt(c.value, c.unit)}
							</strong>
							<span className={styles.limit}>{limitText(c)}</span>
							<p className={styles.detail}>{c.detail}</p>
							{c.basis && <p className={styles.basis}>{c.basis}</p>}
							{c.segments && c.segments.length > 0 && (
								<>
									<button
										type="button"
										className={styles.more}
										aria-expanded={openSeg}
										onClick={() => setOpenSeg((o) => !o)}
									>
										{openSeg
											? 'Hide segments'
											: `All ${c.segments.length} segments`}
									</button>
									{openSeg && (
										<ul className={styles.segs}>
											{c.segments.map((s) => (
												<li key={s.segment}>
													<span>{s.segment}</span>
													<span className={styles.segN}>
														{s.n} forecasts
													</span>
													<span className={styles.segV}>
														{s.bias === null
															? '—'
															: `${s.bias > 0 ? '+' : ''}${(s.bias * 100).toFixed(1)}%`}
													</span>
												</li>
											))}
										</ul>
									)}
								</>
							)}
						</article>
					))}
				</div>
			</section>
			{after?.(m)}
		</>
	);
}
