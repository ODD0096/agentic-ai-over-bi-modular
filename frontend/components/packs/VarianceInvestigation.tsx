'use client';

/* Variance Investigation · Upstream EBITDA (the D2 reference's pop-up; owner, 19 Nov 2026: "the HTML and the photos
   lead"): pick a driver (total, price, volume, lifting cost, other) and a view (the bridge, the trend, by field); the
   driver's figure against the total gap and how it is calculated beside it; the key metrics against budget, prior year
   and forecast below. Every figure is a row of the tile (part bridge · asset · trend · metric); a share is arithmetic
   The AI Insights and recommendations follow below (AnalyseModal). */

import { useState } from 'react';
import { fmt, LineChart, WaterfallColumns, type Fmt, type Row } from './charts';
import styles from './packs.module.css';
import { investigationChecks, type CheckStatus } from './varianceChecks';

const CHECK_CLASS: Record<CheckStatus, string | undefined> = {
	ok: styles.mhOk,
	warn: styles.mhWarn,
	bad: styles.mhBad,
};

const num = (v: unknown) => (v === null || v === undefined || v === '' ? null : Number(v));
const signed = (v: number | null, f: Fmt = 'number') =>
	v === null ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${fmt(Math.abs(v), f)}`;

const DRIVERS = ['Total variance', 'Price', 'Volume', 'Lifting cost', 'Unexplained'] as const;
type Driver = (typeof DRIVERS)[number];
const HOW: Record<Driver, string> = {
	'Total variance':
		'actual EBITDA minus the budget, the fields of the Upstream segment, the last closed month',
	Price: 'the revenue gap that volume does not explain: (actual − budget revenue) − the volume effect',
	Volume: '(actual − planned volume, kboe) × the budget’s revenue per boe',
	'Lifting cost': 'operating cost, actual against budget (a higher cost is a negative effect)',
	Unexplained:
		'what is left of the EBITDA gap after price, volume and lifting cost: not measured by a driver (other cost lines, rounding), the part a reviewer must explain or mark unattributed',
};
type View = 'bridge' | 'trend' | 'asset';

export function VarianceInvestigation({ rows, f }: { rows: Row[]; f: Fmt }) {
	const [driver, setDriver] = useState<Driver>('Total variance');
	const [view, setView] = useState<View>('bridge');
	const bridge = rows.filter((r) => r.part === 'bridge');
	if (!bridge.length) return <p className={styles.empty}>No variance rows for this period.</p>;
	const val = (l: string) => num(bridge.find((r) => r.label === l)?.value);
	const total = (val('Actual') ?? 0) - (val('Budget') ?? 0);
	const figure = driver === 'Total variance' ? total : val(driver);
	const assets = rows
		.filter((r) => r.part === 'asset' && String(r.label).endsWith(`|${driver}`))
		.map((r) => ({ label: String(r.label).split('|')[0]!, value: num(r.value) ?? 0 }))
		.sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
	const big = Math.max(...assets.map((a) => Math.abs(a.value)), 1e-9);
	const trend: Row[] = rows
		.filter((r) => r.part === 'trend')
		.flatMap((r) => [
			{ x: r.label, series: 'Actual', value: r.a },
			{ x: r.label, series: 'Budget', value: r.b },
		]);
	const metrics = rows.filter((r) => r.part === 'metric');
	// the KPI that opens this pop-up is the EBITDA of everything in the filter; this explains its Upstream fields, so
	// the share it explains is stated (VE-P0-06): the group's gap, the fields' part of it, the rest by subtraction
	const scopeRow = (start: string) =>
		rows.find((r) => r.part === 'scope' && String(r.label).startsWith(start));
	const gap = (r: Row | undefined) => {
		const a = num(r?.a);
		const b = num(r?.b);
		return a === null || b === null ? null : a - b;
	};
	const groupGap = gap(scopeRow('All segments'));
	const fieldsGap = gap(scopeRow('Upstream fields'));
	// four checks graded apart, red on a missing input (VE-P0-08; varianceChecks.ts); the side panel's figures are to one
	// decimal so the gap, budget, actual and the checks foot on their face (business review FF-V-03)
	const checks = investigationChecks(rows, (v) => signed(v, 'number1'));
	return (
		<div className={styles.vi}>
			<div className={styles.viTop}>
				<div className={styles.treeSeg} role="radiogroup" aria-label="Driver">
					{DRIVERS.map((d) => (
						<button
							key={d}
							type="button"
							role="radio"
							aria-checked={d === driver}
							className={d === driver ? styles.treeSegOn : undefined}
							onClick={() => setDriver(d)}
						>
							{d}
						</button>
					))}
				</div>
				<div className={styles.mxTabs} role="tablist" aria-label="View">
					{(
						[
							['bridge', 'Bridge'],
							['trend', 'Trend'],
							['asset', 'By field'],
						] as const
					).map(([k, l]) => (
						<button
							key={k}
							type="button"
							role="tab"
							aria-selected={view === k}
							className={view === k ? styles.mxTabOn : styles.mxTab}
							onClick={() => setView(k)}
						>
							{l}
						</button>
					))}
				</div>
			</div>
			<div className={styles.viBody}>
				<div className={styles.viChart}>
					{view === 'bridge' ? (
						<WaterfallColumns
							rows={bridge.map((r) => ({
								step: r.label,
								value: r.value,
								kind: r.kind,
							}))}
							f={f}
						/>
					) : view === 'trend' ? (
						<LineChart rows={trend} f={f} dashed={['Budget']} cmpSeries="Budget" />
					) : (
						<div className={`${styles.rows} ${styles.rowsDiverging}`}>
							{assets.map((a) => {
								const w = Math.max((Math.abs(a.value) / big) * 50, 0.8);
								return (
									<div key={a.label} className={styles.row}>
										<span className={styles.rowLabel}>{a.label}</span>
										<span className={styles.track}>
											<i className={styles.zero} style={{ left: '50%' }} />
											<i
												className={`${styles.bar} ${a.value >= 0 ? styles.barGood : styles.barBad}`}
												style={{
													left: a.value < 0 ? `${50 - w}%` : '50%',
													width: `${w}%`,
												}}
											/>
										</span>
										<span
											className={`${styles.rowVal} ${a.value >= 0 ? styles.good : styles.bad}`}
										>
											{signed(a.value, f)}
										</span>
									</div>
								);
							})}
							<p className={styles.daNote}>{driver} by field, last month, USD m.</p>
						</div>
					)}
				</div>
				<aside className={styles.viSide} aria-label={`${driver} in detail`}>
					<small>{driver} · last month · USD m</small>
					{groupGap !== null && fieldsGap !== null ? (
						<p className={styles.viShare}>
							Group EBITDA {signed(groupGap, 'number1')} vs budget = Upstream fields{' '}
							{signed(fieldsGap, 'number1')}, other segments{' '}
							{signed(groupGap - fieldsGap, 'number1')}.
						</p>
					) : null}
					<b className={figure !== null && figure >= 0 ? styles.good : styles.bad}>
						{signed(figure, 'number1')}
					</b>
					{driver !== 'Total variance' ? (
						<span>
							of a {signed(total, 'number1')} total gap (budget{' '}
							{fmt(val('Budget'), 'number1')} → actual {fmt(val('Actual'), 'number1')}
							)
						</span>
					) : (
						<span>
							Budget {fmt(val('Budget'), 'number1')} → actual{' '}
							{fmt(val('Actual'), 'number1')}
						</span>
					)}
					<p>
						<b>How it is calculated:</b> {HOW[driver]}.
					</p>
					{assets[0] ? (
						<p>
							<b>Largest field:</b> {assets[0].label}{' '}
							{signed(assets[0].value, 'number1')}
						</p>
					) : null}
					<div className={styles.viChecks}>
						{checks
							.filter((c) => !c.quiet)
							.map((c) => (
								<span
									key={c.id}
									className={CHECK_CLASS[c.status]}
									title={`Checks ${c.how}`}
								>
									{c.text}
								</span>
							))}
						<span className={styles.mhOk}>No posting: a review only</span>
						<span className={styles.mhWarn}>FX not split in the data</span>
					</div>
				</aside>
			</div>
			<table className={styles.viTable}>
				<thead>
					<tr>
						<th>Key metrics · Upstream fields, last month</th>
						<th>Actual</th>
						<th>vs Budget</th>
						<th>vs Prior year</th>
						<th>vs Approved forecast</th>
					</tr>
				</thead>
				<tbody>
					{metrics.map((m) => {
						const a = num(m.a);
						const cost = String(m.label).startsWith('Lifting');
						// USD m to one decimal, as the bridge and the side panel (business review FF-V-04): one precision
						const mf: Fmt = cost
							? 'number2'
							: String(m.label).includes('USD m')
								? 'number1'
								: f;
						const d = (x: unknown) => {
							const b = num(x);
							// a comparison the tile does not provide: said as in the tree, never a dash that could read as 0
							if (a === null || b === null) return <td>n/a</td>;
							const v = a - b;
							const good = cost ? v <= 0 : v >= 0;
							return (
								<td className={good ? styles.good : styles.bad}>{signed(v, mf)}</td>
							);
						};
						return (
							<tr key={String(m.label)}>
								<td>{String(m.label)}</td>
								<td>{fmt(a, mf)}</td>
								{d(m.b)}
								{d(m.py)}
								{d(m.fc)}
							</tr>
						);
					})}
				</tbody>
			</table>
		</div>
	);
}
