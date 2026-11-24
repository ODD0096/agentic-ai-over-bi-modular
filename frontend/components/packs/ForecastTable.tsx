'use client';

/* Forecasts by metric (owner, 19 Nov 2026, the photo of the earlier build): per metric the approved forecast for the
   next twelve months with its model and back-test accuracy. Owner, 20 Nov 2026: the year to date comes first — the
   actual against the prior year, the AOP and the forecast, the differences in colour — then model and accuracy; the
   best other candidate is in the detail pop-up. A row opens the forecast detail (its candidates, drivers, back-test and lineage,
   with AI Insights) as a pop-up. A metric whose model governance has not approved shows no forecast, only its
   candidates. Every figure is a row of the tile; the forecast is the approved run's own. */

import { useContext } from 'react';
import { engineName, fmt, OpenDetail, type Fmt, type Row } from './charts';
import styles from './packs.module.css';

const num = (v: unknown) => (v === null || v === undefined || v === '' ? null : Number(v));
const engine = engineName;

export function ForecastTable({ rows, opens }: { rows: Row[]; opens?: string }) {
	const open = useContext(OpenDetail);
	const metrics = rows.filter((r) => r.part === 'metric');
	if (!metrics.length) return <p className={styles.empty}>No forecast per metric yet.</p>;
	const cost = (r: Row) => r.prediction === 'Operating costs';
	/* a value against its reference: the reference, and the difference in colour by meaning (a cost is better lower;
	   within 1% is neutral ink, owner's colour rule) */
	const vs = (r: Row, value: unknown, base: unknown, title: string) => {
		const a = num(value);
		const b = num(base);
		if (b === null) return <td title={`${title}: not in the data`}>—</td>;
		const f: Fmt = r.unit === 'kboe/d' ? 'number1' : 'number';
		if (a === null) return <td>{fmt(b, f)}</td>;
		const d = (a - b) / Math.abs(b);
		const good = cost(r) ? d <= 0 : d >= 0;
		const tone = Math.abs(d) < 0.01 ? undefined : good ? styles.good : styles.bad;
		return (
			<td title={`${title}: ${fmt(b, f)}`}>
				<small className={styles.ftRef}>{fmt(b, f)}</small>{' '}
				<b className={tone}>
					{d > 0 ? '+' : d < 0 ? '−' : ''}
					{Math.abs(d * 100).toFixed(1)}%
				</b>
			</td>
		);
	};
	return (
		<div className={styles.ft}>
			<table className={styles.ftTable}>
				<thead>
					<tr>
						<th>Metric</th>
						{/* owner, 20 Nov 2026: the year to date first — actual against the prior year, the AOP and the
						    forecast — then the model and its accuracy, then the next twelve months */}
						<th>Actual, year to date</th>
						<th>vs. prior year</th>
						<th>vs. AOP</th>
						<th title={`The estimate before the newest (${String(metrics[0]?.fcst_version ?? '')}): the newest already holds the actuals`}>
							vs. forecast
						</th>
						<th>Model</th>
						<th>Accuracy</th>
						{/* the basis on the face: twelve months, not the financial year the KPI row shows (review,
						    19 Nov 2026: 18,403 here beside a 17,927 FY forecast read as two forecasts of one thing) */}
						<th title={String(metrics[0]?.window ?? '')}>Forecast · next 12 months</th>
						<th>vs. plan, same months</th>
					</tr>
				</thead>
				<tbody>
					{metrics.map((r) => {
						const f: Fmt = r.unit === 'kboe/d' ? 'number1' : 'number';
						const acc = num(r.accuracy);
						return (
							<tr
								key={String(r.prediction)}
								className={styles.ftRow}
								tabIndex={0}
								onClick={() => open?.(opens ?? 'explorer', String(r.prediction))}
								onKeyDown={(e) => {
									if (e.key === 'Enter')
										open?.(opens ?? 'explorer', String(r.prediction));
								}}
								aria-label={`${String(r.label)}: open the forecast detail`}
							>
								<th scope="row">
									{String(r.label)} <small>({String(r.unit)})</small>
									<span className={styles.ftDetails} aria-hidden="true">
										Details
									</span>
								</th>
								<td className={styles.ftFc}>{fmt(num(r.actual), f)}</td>
								{vs(r, r.actual, r.actual_py, 'Same months a year earlier')}
								{vs(r, r.actual, r.aop, 'AOP (the year’s budget), same months')}
								{vs(r, r.actual, r.fcst, `Forecast ${String(r.fcst_version ?? '')}, same months`)}
								<td>{engine(r.model)}</td>
								<td>{acc === null ? '—' : `${acc.toFixed(2)}%`}</td>
								<td>
									{r.approved === true ? (
										fmt(num(r.forecast), f)
									) : (
										<span
											className={styles.ftPending}
											title="Its model is not approved yet: no forecast is shown"
										>
											Awaiting approval
										</span>
									)}
								</td>
								{vs(r, r.forecast, r.plan, 'Plan, same months')}
							</tr>
						);
					})}
				</tbody>
			</table>
			<p className={styles.mxNote}>
				{String(metrics[0]?.window ?? '')} · the promoted forecast is the approved
				run&apos;s own; accuracy = 100 − the average % error over the back-test (trained on
				the earlier years, tested on the last year); a model not approved shows no forecast.
				{/* what the plan of the same months is (screen audit, 20 Nov 2026: 18,097 here and a FY27 budget of
				    18,131 on Scenario Planning are different windows, said so) */}
				{metrics[0]?.plan_basis
					? ` Plan, same months: ${String(metrics[0].plan_basis)}.`
					: ''}
			</p>
		</div>
	);
}
