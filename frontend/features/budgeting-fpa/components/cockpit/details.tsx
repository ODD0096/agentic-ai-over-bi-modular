// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* The pop-up bodies of the cockpit that are more than the card enlarged (photos 04, 08, 09, 11, 13, 14, 15, 17).
   Each reads the dashboard's detail tiles (detail: true in modules/fpa_cockpit/dashboards) and states its arithmetic. */

import { useState } from 'react';
import { fmt, type Row } from '@/components/packs/charts';
import {
	BarRows,
	EmptySlot,
	LineChart,
	StatusPill,
	Table,
	monthLabel,
	n,
	rowsOf,
	s,
	seriesOf,
	signed,
	tileOf,
	tone,
	type CockpitDash,
} from './kit';
import c from '@/components/fpaCockpit/cockpit.module.css';

const INK = '#1c1c1f';
const YELLOW = '#e2c524';
const GREY = '#9a9ca2';
const RED = '#e0452e';
const GREEN = '#2f9e6a';
const ORANGE = '#e8833a';
const DRIVER_COLOURS = [
	'#1c1c1f',
	'#5f8fa8',
	'#8fb08a',
	'#c99a3c',
	'#7d8da3',
	'#b7b9c0',
	'#d6ab7c',
	'#3b3c43',
];

// ================================================================================================ LE FY (photo 04)

export function LePopup({ d }: { d: CockpitDash }) {
	const [cum, setCum] = useState(false);
	const sp = rowsOf(d, 'le_split')[0];
	const months = rowsOf(d, 'le_month');
	const outlook = rowsOf(d, 'outlook');
	const today = (d.windows.cur_end ?? '').slice(0, 8) + '01';
	const acc = (pts: { x: string; y: number | null }[]) => {
		let run = 0;
		return pts.map((p) => ({ x: p.x, y: p.y === null ? null : (run += p.y) }));
	};
	const act = seriesOf(outlook, 'Actual');
	const le = seriesOf(outlook, 'Latest estimate');
	const bud = seriesOf(outlook, 'Budget');
	const actC = acc(act);
	const leC = (() => {
		let run = actC.length ? (actC[actC.length - 1].y ?? 0) : 0;
		return le.map((p) => ({ x: p.x, y: p.y === null ? null : (run += p.y) }));
	})();
	const series = cum
		? [
				{ name: 'Actual', points: actC, color: YELLOW, area: true },
				{
					name: 'Forecast',
					points: [...actC.slice(-1), ...leC],
					color: ORANGE,
					dashed: true,
					width: 2.2,
				},
				{ name: 'Budget', points: acc(bud), color: GREY, dashed: true },
			]
		: [
				{ name: 'Actual', points: act, color: YELLOW, area: true },
				{
					name: 'Forecast',
					points: [...act.slice(-1), ...le],
					color: ORANGE,
					dashed: true,
					width: 2.2,
				},
				{ name: 'Budget', points: bud, color: GREY, dashed: true },
			];
	if (!sp)
		return (
			<p className={c.empty}>{tileOf(d, 'le_split')?.error ?? 'No rows for this period.'}</p>
		);
	const a = n(sp.actual_to_date) ?? 0;
	const f = n(sp.forecast_rest) ?? 0;
	const l = n(sp.le_fy) ?? 0;
	const bt = n(sp.budget_to_date) ?? 0;
	const br = n(sp.budget_rest) ?? 0;
	const bf = n(sp.budget_fy) ?? 0;
	return (
		<div className={c.widgetBig}>
			<div className={c.sumRow}>
				<div className={c.sumBox}>
					<div className={c.sumLabel}>
						Actual {s(sp.first_month)} to {s(sp.last_closed)}
					</div>
					<div className={c.sumValue}>{fmt(a)}</div>
					<div className={c.small}>
						budget {fmt(bt)} · <span className={tone(a - bt)}>{signed(a - bt)}</span>
					</div>
				</div>
				<span className={c.op}>+</span>
				<div className={`${c.sumBox} ${c.sumBoxHot}`}>
					<div className={c.sumLabel}>
						Forecast {s(sp.first_open)} to {s(sp.last_month)}
					</div>
					<div className={c.sumValue}>{fmt(f)}</div>
					<div className={c.small}>
						budget {fmt(br)} · <span className={tone(f - br)}>{signed(f - br)}</span>
					</div>
				</div>
				<span className={c.op}>=</span>
				<div className={`${c.sumBox} ${c.sumBoxLead}`}>
					<div className={c.sumLabel}>Latest estimate {s(sp.le_name)} · FY</div>
					<div className={c.sumValue}>{fmt(l)}</div>
					<div className={`${c.small} ${tone(l - bf)}`}>
						{l - bf >= 0 ? 'Surplus' : 'Shortfall'} {signed(l - bf)} vs budget {fmt(bf)}
					</div>
				</div>
			</div>
			<p className={c.note} style={{ marginTop: -8 }}>
				{fmt(a)} + {fmt(f)} = {fmt(a + f)}; the latest estimate&apos;s own full year is{' '}
				{fmt(l)}.
			</p>
			<div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
				<div className={c.sectionLabel}>EBITDA by month · USD m</div>
				<div className={c.toggle}>
					<button type="button" aria-pressed={!cum} onClick={() => setCum(false)}>
						Monthly
					</button>
					<button type="button" aria-pressed={cum} onClick={() => setCum(true)}>
						Cumulative
					</button>
				</div>
			</div>
			<LineChart height={240} today={today} series={series} />
			<div className={c.two} style={{ marginTop: 10 }}>
				<div>
					<div className={c.sectionLabel}>By entity</div>
					<BarRows
						rows={rowsOf(d, 'le_entity').map((r) => ({
							label: s(r.label),
							value: n(r.value),
						}))}
					/>
				</div>
				<div>
					<div className={c.sectionLabel}>By region</div>
					<BarRows
						rows={rowsOf(d, 'le_region').map((r) => ({
							label: s(r.label),
							value: n(r.value),
						}))}
					/>
				</div>
			</div>
			<div style={{ maxHeight: 240, overflow: 'auto', marginTop: 12 }}>
				<Table
					rows={months}
					cols={[
						{ key: 'month', label: 'Month' },
						{
							key: 'kind',
							label: 'Type',
							render: (r) => (
								<span className={s(r.kind) === 'Actual' ? c.good : c.warn}>
									{s(r.kind)}
								</span>
							),
						},
						{ key: 'value', label: 'Actual or forecast', f: 'number' },
						{ key: 'budget', label: 'Budget', f: 'number' },
						{
							key: 'variance',
							label: 'Variance',
							num: true,
							render: (r) => (
								<span className={tone(r.variance)}>{signed(r.variance)}</span>
							),
						},
					]}
				/>
			</div>
		</div>
	);
}

// ================================================================================================ forecast detail (08, 09)

export function ForecastDetail({ d, metric }: { d: CockpitDash; metric: string }) {
	const cands = rowsOf(d, 'fd_candidates').filter((r) => s(r.prediction) === metric);
	const promoted = cands.find((r) => r.promoted === true || s(r.promoted) === 'true');
	const strip = [promoted, ...cands.filter((r) => r !== promoted)]
		.filter((r): r is Row => !!r)
		.slice(0, 3);
	const [pick, setPick] = useState(0);
	const [tab, setTab] = useState<'metrics' | 'drivers' | 'accuracy' | 'lineage'>('metrics');
	const by = rowsOf(d, 'by_metric').find((r) => s(r.metric) === metric);
	const unit = s(by?.unit);
	const fs = rowsOf(d, 'fd_series').filter((r) => s(r.prediction) === metric);
	const today = (d.windows.cur_end ?? '').slice(0, 8) + '01';
	const [show, setShow] = useState<Record<string, boolean>>({
		Actuals: true,
		Forecast: true,
		Plan: true,
		Band: true,
	});
	const actuals = seriesOf(fs, 'Actuals');
	const fc = seriesOf(fs, 'Forecast');
	const plan = seriesOf(fs, 'Plan');
	const drivers = rowsOf(d, 'fd_drivers').filter((r) => s(r.prediction) === metric);
	const dseries = rowsOf(d, 'fd_driver_series').filter((r) => s(r.prediction) === metric);
	const [dShow, setDShow] = useState<Record<string, boolean>>({});
	const fmtU = unit === 'kboe/d' ? 'number1' : 'number';
	const f = n(by?.forecast);
	const pl = n(by?.plan);
	const pr = n(by?.prior);
	// drivers rescaled to the metric's range (min–max of the metric's actuals), so their shapes can be compared
	const ys = actuals.map((p) => p.y).filter((y): y is number => y !== null);
	const lo = Math.min(...ys);
	const hi = Math.max(...ys);
	const rescaled = drivers.map((dr, i) => {
		const pts = seriesOf(dseries, s(dr.driver_label));
		const v = pts.map((p) => p.y).filter((y): y is number => y !== null);
		const a = Math.min(...v);
		const b = Math.max(...v);
		return {
			name: s(dr.driver_label),
			points: pts.map((p) => ({
				x: p.x,
				y: p.y === null || b === a ? null : lo + ((p.y - a) / (b - a)) * (hi - lo),
			})),
			color: DRIVER_COLOURS[i % DRIVER_COLOURS.length],
			width: 1.4,
		};
	});
	const back = rowsOf(d, 'fd_backtest').filter((r) => s(r.prediction) === metric);
	const lin = rowsOf(d, 'fd_lineage').find((r) => s(r.prediction) === metric);
	return (
		<div className={c.widgetBig}>
			<div className={c.candStrip} role="radiogroup" aria-label="Candidate models">
				{strip.map((r, i) => {
					const isP = r === promoted;
					return (
						<button
							key={s(r.engine)}
							type="button"
							role="radio"
							aria-checked={pick === i}
							className={`${c.cand} ${pick === i ? c.candOn : ''}`}
							onClick={() => setPick(i)}
						>
							<div style={{ display: 'flex', justifyContent: 'space-between' }}>
								<b style={{ fontSize: 13 }}>
									{s(r.engine)} {isP ? s(lin?.model_version) : ''}
								</b>
								<span className={c.small}>{isP ? 'promoted' : s(r.engine)}</span>
							</div>
							<div
								className={c.figs}
								style={{ gridTemplateColumns: '1fr 1fr', marginTop: 6 }}
							>
								<div>
									<div className={c.sumLabel}>ACCURACY</div>
									<div>{fmt(r.accuracy_pct, 'number2')}%</div>
								</div>
								<div>
									<div className={c.sumLabel}>RMSE %</div>
									<div>{fmt(r.rmse_pct, 'number2')}%</div>
								</div>
								<div>
									<div className={c.sumLabel}>OPEN MONTHS</div>
									<div>{isP ? fmt(r.value_open, fmtU) : '—'}</div>
								</div>
								<div>
									<div className={c.sumLabel}>VS PLAN</div>
									<div>
										{isP && pl !== null && f !== null ? (
											<span className={tone(f - pl)}>
												{signed((f / pl - 1) * 100, 'number2')}%
											</span>
										) : (
											'—'
										)}
									</div>
								</div>
							</div>
						</button>
					);
				})}
			</div>
			<p className={c.note}>
				Only the promoted model&apos;s forecast is approved and stored; the other candidates
				carry their back-test only.
			</p>
			<div
				className={c.figs}
				style={{ gridTemplateColumns: 'repeat(4, minmax(0,1fr))', margin: '10px 0' }}
			>
				<div>
					<div className={c.sumLabel}>FORECAST, OPEN MONTHS</div>
					<div className={c.sumValue} style={{ fontSize: 18 }}>
						{fmt(f, fmtU)}
					</div>
				</div>
				<div>
					<div className={c.sumLabel}>VS PRIOR FORECAST</div>
					<div className={c.muted}>— not connected yet</div>
				</div>
				<div>
					<div className={c.sumLabel}>VS PLAN</div>
					<div>
						{pl !== null && f !== null ? (
							<>
								{fmt(pl, fmtU)}{' '}
								<span className={tone(f - pl)}>
									{signed((f / pl - 1) * 100, 'number2')}%
								</span>
							</>
						) : (
							'—'
						)}
					</div>
				</div>
				<div>
					<div className={c.sumLabel}>VS PRIOR YEAR</div>
					<div>
						{pr !== null && f !== null ? (
							<>
								{fmt(pr, fmtU)}{' '}
								<span className={tone(f - pr)}>
									{signed((f / pr - 1) * 100, 'number2')}%
								</span>
							</>
						) : (
							'—'
						)}
					</div>
				</div>
			</div>
			<div className={c.subTabs} role="tablist">
				{(
					[
						['metrics', 'Metrics'],
						['drivers', 'Drivers'],
						['accuracy', 'Accuracy & back-test'],
						['lineage', 'Assumptions & lineage'],
					] as const
				).map(([k2, label]) => (
					<button
						key={k2}
						type="button"
						role="tab"
						aria-selected={tab === k2}
						onClick={() => setTab(k2)}
					>
						{label}
					</button>
				))}
			</div>
			{tab === 'metrics' && (
				<div className={c.chartRow}>
					<LineChart
						height={260}
						today={today}
						unit={unit}
						f={unit === 'kboe/d' ? 'number1' : 'number'}
						band={
							show.Band
								? {
										lo: seriesOf(fs, 'P10'),
										hi: seriesOf(fs, 'P90'),
										color: 'rgba(232,131,58,0.16)',
									}
								: undefined
						}
						series={[
							...(show.Actuals
								? [{ name: 'Actuals', points: actuals, color: YELLOW, area: true }]
								: []),
							...(show.Forecast
								? [
										{
											name: 'Forecast',
											points: [...actuals.slice(-1), ...fc],
											color: ORANGE,
											dashed: true,
											width: 2.2,
										},
									]
								: []),
							...(show.Plan
								? [{ name: 'Plan', points: plan, color: GREY, dashed: true }]
								: []),
						]}
					/>
					<div className={c.checks}>
						{[
							['Actuals', YELLOW],
							['Forecast', ORANGE],
							['Plan', GREY],
							['Band', 'rgba(232,131,58,0.5)'],
						].map(([k2, col]) => (
							<label key={k2}>
								<input
									type="checkbox"
									checked={show[k2] ?? true}
									onChange={(e) => setShow({ ...show, [k2]: e.target.checked })}
								/>
								<span style={{ color: col }}>●</span>{' '}
								{k2 === 'Band' ? 'P10–P90 band' : k2}
							</label>
						))}
						<label title="Only one approved run is stored per metric">
							<input type="checkbox" disabled /> Prior forecast{' '}
							<span className={c.small}>· not connected yet</span>
						</label>
					</div>
				</div>
			)}
			{tab === 'drivers' && (
				<>
					<div className={c.chartRow}>
						<LineChart
							height={260}
							today={today}
							unit={unit}
							series={[
								{ name: metric, points: actuals, color: YELLOW, area: true },
								...rescaled.filter((x) => dShow[x.name] !== false),
							]}
						/>
						<div className={c.checks}>
							{rescaled.map((x) => (
								<label key={x.name}>
									<input
										type="checkbox"
										checked={dShow[x.name] !== false}
										onChange={(e) =>
											setDShow({ ...dShow, [x.name]: e.target.checked })
										}
									/>
									<span style={{ color: x.color }}>●</span> {x.name}
								</label>
							))}
						</div>
					</div>
					<p className={c.note}>
						Drivers rescaled to the metric&apos;s range (each driver&apos;s own minimum
						to maximum). Correlation: Pearson, monthly values over the months both
						series have.
					</p>
					<Table
						rows={drivers}
						cols={[
							{
								key: 'driver_label',
								label: 'Driver',
								render: (r) => <b>{s(r.driver_label)}</b>,
							},
							{ key: 'unit', label: 'Unit' },
							{ key: 'correlation', label: 'Correlation', f: 'number2' },
							{
								key: 'lag',
								label: 'Lag',
								render: () => <span className={c.muted}>not connected yet</span>,
							},
							{ key: 'latest', label: 'Latest', f: 'number2' },
							{
								key: 'used',
								label: 'Used by model',
								render: (r) => <span className={c.good}>{s(r.used)}</span>,
							},
							{ key: 'source', label: 'Source' },
						]}
					/>
				</>
			)}
			{tab === 'accuracy' && (
				<>
					<Table
						rows={cands}
						cols={[
							{
								key: 'engine',
								label: 'Model',
								render: (r) => (
									<>
										{s(r.engine)}{' '}
										{r === promoted ? <StatusPill status="promoted" /> : null}
									</>
								),
							},
							{ key: 'accuracy_pct', label: 'Accuracy %', f: 'number2' },
							{ key: 'rmse_pct', label: 'RMSE %', f: 'number2' },
							{ key: 'wape_pct', label: 'WAPE %', f: 'number2' },
							{ key: 'n_origins', label: 'Back-tests', f: 'number' },
						]}
					/>
					<div className={c.sectionLabel}>Promoted model · WAPE by back-test origin</div>
					<LineChart
						height={180}
						f="number1"
						series={[
							{
								name: 'WAPE %',
								points: back
									.filter((r) => r.promoted === true || s(r.promoted) === 'true')
									.map((r) => ({
										x: s(r.origin_month).slice(0, 10),
										y: n(r.wape_pct),
									})),
								color: INK,
							},
						]}
					/>
				</>
			)}
			{tab === 'lineage' &&
				(lin ? (
					<Table
						rows={[
							{ k: 'Approved run', v: s(lin.forecast_run_id) },
							{ k: 'Model version', v: s(lin.model_version) },
							{ k: 'Trained to', v: s(lin.prediction_as_of) },
							{ k: 'Authorised by', v: s(lin.authorized_by) },
							{ k: 'Published', v: s(lin.published_at) },
							{ k: 'Series', v: s(lin.series_table) },
							{ k: 'Unit', v: s(lin.unit) },
						]}
						cols={[
							{ key: 'k', label: 'Item' },
							{ key: 'v', label: 'Value' },
						]}
					/>
				) : (
					<EmptySlot
						what="The approved run of this metric."
						why="No approved forecast is stored for it."
					/>
				))}
		</div>
	);
}

// ================================================================================================ burn-down (11, 13, 15)

export function BurnChart({
	d,
	code,
	height = 260,
	compact = false,
}: {
	d: CockpitDash;
	code: string;
	height?: number;
	compact?: boolean;
}) {
	const r = rowsOf(d, 'burn').find((x) => s(x.code) === code);
	const hist = rowsOf(d, 'burn_monthly')
		.filter((x) => s(x.code) === code)
		.map((x) => ({ x: s(x.x).slice(0, 10), y: n(x.value) }));
	if (!r || !hist.length) return <p className={c.empty}>No rows for this budget code.</p>;
	const budget = n(r.budget) ?? 0;
	const pace = n(r.pace) ?? 0;
	const left = n(r.months_left) ?? 0;
	const last = hist[hist.length - 1];
	const year = Number(last.x.slice(0, 4));
	const monthIso = (m: number) => `${year}-${String(m).padStart(2, '0')}-01`;
	const lastM = Number(last.x.slice(5, 7));
	const ahead = Array.from({ length: left }, (_, i) => lastM + i + 1);
	const forecast = [
		last,
		...ahead.map((m, i) => ({ x: monthIso(m), y: (last.y ?? 0) - pace * (i + 1) })),
	];
	const even = Array.from({ length: 12 }, (_, i) => ({
		x: monthIso(i + 1),
		y: budget * (1 - (i + 1) / 12),
	}));
	const afterCom = [
		{ x: last.x, y: n(r.available) },
		...ahead.map((m) => ({ x: monthIso(m), y: n(r.available) })),
	];
	const over = (n(r.gap) ?? 0) < 0;
	const series = [
		{ name: 'Remaining budget', points: hist, color: YELLOW, area: true },
		{
			name: 'At current pace',
			points: forecast,
			color: over ? RED : GREEN,
			dashed: true,
			width: 2.4,
		},
		{ name: 'Even pace', points: even, color: GREY, dashed: true, width: 1.2 },
		{
			name: 'Remaining after commitments',
			points: afterCom,
			color: '#c99a3c',
			dashed: true,
			width: 1.2,
		},
	];
	return (
		<>
			<LineChart
				height={height}
				compact={compact}
				f="number1"
				unit="USD m"
				today={last.x}
				series={series}
				hline={{ y: 0, color: RED, label: 'Budget used up' }}
			/>
		</>
	);
}

export function BurnPopup({ d, initial }: { d: CockpitDash; initial: string }) {
	const burn = rowsOf(d, 'burn');
	const [code, setCode] = useState(initial);
	const r = burn.find((x) => s(x.code) === code) ?? burn[0];
	if (!r) return <p className={c.empty}>No budget codes in scope.</p>;
	const budget = n(r.budget) ?? 0;
	const spent = n(r.spent) ?? 0;
	const committed = n(r.committed) ?? 0;
	const avail = n(r.available) ?? 0;
	const pace = n(r.pace) ?? 0;
	const plan = n(r.plan_pace) ?? 0;
	const left = n(r.months_left) ?? 0;
	const gap = n(r.gap) ?? 0;
	const elapsed = 12 - left;
	const aheadToDate = spent - (budget * elapsed) / 12;
	const runAbove = (pace - plan) * left;
	const overrun = Math.max(0, -gap);
	const risk = burn.filter((x) => s(x.runs_out) !== 'Not this year');
	const reqs = rowsOf(d, 'cr_lines').filter(
		(x) =>
			s(x.request_status) === 'Pending' &&
			(s(x.to_line).startsWith(s(r.code)) || s(x.from_line).startsWith(s(r.code))),
	);
	const surplus = [...burn]
		.filter((x) => s(x.code) !== s(r.code) && (n(x.gap) ?? 0) > 0)
		.sort((a, b) => (n(b.gap) ?? 0) - (n(a.gap) ?? 0))[0];
	const projectedRest = pace * left;
	return (
		<div className={c.chartRow} style={{ gridTemplateColumns: 'minmax(0,1fr) 220px' }}>
			<div className={c.widgetBig}>
				<div className={c.figs}>
					<div>
						<div className={c.sumLabel}>BUDGET CODE</div>
						<select
							value={s(r.code)}
							onChange={(e) => setCode(e.target.value)}
							aria-label="Budget code"
						>
							{burn.map((x) => (
								<option key={s(x.code)} value={s(x.code)}>
									{s(x.code)} · {s(x.name)}
								</option>
							))}
						</select>
					</div>
					<div>
						<div className={c.sumLabel}>BUDGET</div>
						<div className={c.sumValue} style={{ fontSize: 20 }}>
							{fmt(budget, 'number1')}
						</div>
					</div>
					<div>
						<div className={c.sumLabel}>SPENT</div>
						<div className={c.sumValue} style={{ fontSize: 20 }}>
							{fmt(spent, 'number1')}
						</div>
						<div className={c.small}>
							{fmt((spent / (budget || 1)) * 100)}% · {fmt((elapsed / 12) * 100)}% of
							year
						</div>
					</div>
					<div>
						<div className={c.sumLabel}>AVAILABLE NOW</div>
						<div
							className={`${c.sumValue} ${avail < 0 ? c.bad : ''}`}
							style={{ fontSize: 20 }}
						>
							{fmt(avail, 'number1')}
						</div>
						<div className={c.small}>budget − actual − commitments</div>
					</div>
					<div>
						<div className={c.sumLabel}>SPEND PACE / MONTH</div>
						<div
							className={`${c.sumValue} ${pace > plan ? c.bad : c.good}`}
							style={{ fontSize: 20 }}
						>
							{fmt(pace, 'number1')}
						</div>
						<div className={c.small}>plan {fmt(plan, 'number1')} (budget ÷ 12)</div>
					</div>
					<div>
						<div className={c.sumLabel}>FORECAST YEAR-END GAP</div>
						<div
							className={`${c.sumValue} ${gap < 0 ? c.bad : c.good}`}
							style={{ fontSize: 20 }}
						>
							{gap < 0 ? 'Over' : 'Within'} {fmt(Math.abs(gap), 'number1')}
						</div>
						<div className={c.small}>
							forecast spend {fmt(spent + projectedRest, 'number1')} vs budget{' '}
							{fmt(budget, 'number1')}
						</div>
					</div>
				</div>
				<div className={c.sumLabel} style={{ marginTop: 10 }}>
					RUNS OUT
				</div>
				<div
					className={s(r.runs_out) === 'Not this year' ? c.good : c.bad}
					style={{ fontSize: 20 }}
				>
					{s(r.runs_out)}
				</div>
				{avail < 0 && (
					<div className={c.banner}>
						<b>Budget adjustment needed · {fmt(-avail, 'number1')}.</b> Actual plus open
						commitments exceed the budget by this amount.
					</div>
				)}
				<BurnChart d={d} code={s(r.code)} />
				<p className={c.note}>
					<b>How to read it:</b> the grey line is the even pace that uses exactly the full
					budget by December. Forecast below the grey line means spending faster than the
					year passes; where it reaches zero, the budget runs out before year end.
				</p>
				<div className={c.two}>
					<div>
						<div className={c.sectionLabel}>
							Why it runs out · projected overrun {fmt(overrun, 'number1')}
						</div>
						<BarRows
							f="number1"
							signedValues
							colorBySign
							better="down"
							rows={[
								{ label: 'Spent ahead of plan to date', value: aheadToDate },
								{ label: `Run-rate above plan × ${left} months`, value: runAbove },
							]}
						/>
						<p className={c.note}>
							Spent − budget × {elapsed}/12, and (pace − budget ÷ 12) × {left};
							together they are the projected overrun.
						</p>
						<div className={c.sectionLabel}>Attributed to</div>
						<p className={c.note}>
							The attribution of this overrun is not connected yet; it comes from the
							variance analysis of the ERP postings and purchase orders.
						</p>
					</div>
					<div>
						<div className={c.sectionLabel}>Options</div>
						<ul style={{ margin: 0, paddingLeft: 16, fontSize: 12, lineHeight: 1.7 }}>
							{reqs.map((x) => (
								<li key={s(x.request_id)}>
									<b>{s(x.request_id)}</b> {s(x.request_type)}{' '}
									{fmt(x.amount_usd_m, 'number1')} from {s(x.from_line) || '—'}{' '}
									<StatusPill status={s(x.request_status)} />
								</li>
							))}
							{surplus && (
								<li>
									Transfer from <b>{s(surplus.code)}</b> {s(surplus.name)}:
									forecast surplus {fmt(surplus.gap, 'number1')}
								</li>
							)}
							{left > 0 && (
								<li>
									Reduce run-rate to{' '}
									{fmt(Math.max(0, (budget - spent) / left), 'number1')} per month
									to stay within budget
								</li>
							)}
							{projectedRest > 0 && (
								<li>
									Open commitments {fmt(committed, 'number1')} cover{' '}
									{fmt(Math.min(1, committed / projectedRest) * 100)}% of the
									projected remaining spend
								</li>
							)}
						</ul>
					</div>
				</div>
			</div>
			<aside>
				<div className={c.sectionLabel} style={{ marginTop: 0 }}>
					Run-out risk · {risk.length} of {burn.length} codes
				</div>
				{risk.map((x) => (
					<button
						key={s(x.code)}
						type="button"
						className={`${c.listItem} ${c.treeBtn}`}
						style={{ width: '100%', display: 'block' }}
						onClick={() => setCode(s(x.code))}
					>
						<div style={{ display: 'flex', justifyContent: 'space-between' }}>
							<b>{s(x.code)}</b>
							<span className={`${c.pill} ${c.pillBad}`}>
								Out {s(x.runs_out).slice(0, 3)}
							</span>
						</div>
						<div className={c.small}>{s(x.name)}</div>
						<div className={c.small}>
							Available now {fmt(Math.max(0, n(x.available) ?? 0), 'number1')}
							{(n(x.available) ?? 0) < 0
								? ` · budget adjustment needed ${fmt(-(n(x.available) ?? 0), 'number1')}`
								: ''}
						</div>
					</button>
				))}
			</aside>
		</div>
	);
}

// ================================================================================================ Budget FY (14)

export function BudgetFigures({ d }: { d: CockpitDash }) {
	const rows = rowsOf(d, 'budget_split');
	const kpi = rowsOf(d, 'kpis').find((r) => s(r.label) === 'Budget');
	const dims = Array.from(new Set(rows.map((r) => s(r.dim))));
	return (
		<div className={c.widgetBig}>
			<div className={c.sumValue} style={{ fontSize: 30 }}>
				{fmt(kpi?.value)}
			</div>
			<div className={c.small}>{s(kpi?.sub)}</div>
			{dims.map((dim) => (
				<div key={dim}>
					<div className={c.sectionLabel}>{dim}</div>
					<BarRows
						f="number1"
						rows={rows
							.filter((r) => s(r.dim) === dim)
							.map((r) => ({ label: s(r.label), value: n(r.value) }))}
					/>
				</div>
			))}
		</div>
	);
}

// ================================================================================================ Active cycles (17)

export function Gantt({ d }: { d: CockpitDash }) {
	const rows = rowsOf(d, 'gantt');
	if (!rows.length) return <p className={c.empty}>No cycles.</p>;
	const today = s(rows[0].today);
	const t = (iso: string) => new Date(`${iso}T00:00:00Z`).getTime();
	const T = t(today);
	const mStart = Date.UTC(new Date(T).getUTCFullYear(), new Date(T).getUTCMonth(), 1);
	const mEnd = Date.UTC(new Date(T).getUTCFullYear(), new Date(T).getUTCMonth() + 1, 0);
	const colour = (r: Row) =>
		s(r.state) === 'Done' ? GREEN : s(r.state) === 'On time' ? INK : RED;
	const section = (list: Row[], lo: number, hi: number) => (
		<div>
			{list.map((r, i) => {
				const a = Math.max(lo, t(s(r.start)));
				const b = Math.min(hi, t(s(r.finish)));
				const L = ((a - lo) / (hi - lo)) * 100;
				const W = Math.max(2, ((b - a) / (hi - lo)) * 100);
				return (
					<div key={i} className={c.ganttRow}>
						<span>
							{s(r.process)}
							<span className={c.small}>
								{' '}
								{s(r.step)}{' '}
								{s(r.owner) || (s(r.state) === 'Done' ? 'completed' : '')}
							</span>
						</span>
						<div className={c.ganttTrack}>
							<div
								className={c.ganttBar}
								style={{ left: `${L}%`, width: `${W}%`, background: colour(r) }}
							>
								{s(r.progress)}
							</div>
							{T >= lo && T <= hi && (
								<div
									className={c.ganttToday}
									style={{ left: `${((T - lo) / (hi - lo)) * 100}%` }}
								/>
							)}
						</div>
					</div>
				);
			})}
		</div>
	);
	const inMonth = rows.filter((r) => t(s(r.finish)) >= mStart && t(s(r.start)) <= mEnd);
	const lo = Math.min(...rows.map((r) => t(s(r.start))));
	const hi = Math.max(...rows.map((r) => t(s(r.finish))), T);
	const monthName = new Date(T).toLocaleString('en', { month: 'long', timeZone: 'UTC' });
	return (
		<div className={c.widgetBig}>
			<div className={c.sectionLabel} style={{ marginTop: 0 }}>
				{monthName} · red line = today
			</div>
			{section(inMonth, mStart, mEnd)}
			<div className={c.sectionLabel}>Every cycle over its whole span</div>
			{section(rows, lo, hi)}
			<p className={c.note}>
				Red = late or blocked, black = on time, green = done. Span: first step started to
				the last step due or completed. {monthLabel(new Date(lo).toISOString())} to{' '}
				{monthLabel(new Date(hi).toISOString())}.
			</p>
		</div>
	);
}
