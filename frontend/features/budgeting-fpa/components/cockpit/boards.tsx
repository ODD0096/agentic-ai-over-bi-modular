// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* The seven FP&A cockpit dashboards (owner's reference build, photos 01–18, 17 Nov 2026): for each, the KPI strip and
   the cards, each card's pop-up body. Every figure is a row of the dashboard's tiles (modules/fpa_cockpit/dashboards),
   or arithmetic on rows stated on the widget. */

import { Fragment, useState, type ReactNode } from 'react';
import { Columns, Waterfall, fmt, type Fmt, type Row } from '@/components/packs/charts';
import type { Tile } from '@/components/packs/tiles';
import { ScenarioPanel } from './ScenarioPanel';
import {
	BarRows,
	Card,
	EmptySlot,
	KpiStrip,
	LineChart,
	Ring,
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
	type KpiItem,
	type Series,
} from './kit';
import type { PopupSpec } from './Popup';
import { BudgetFigures, BurnChart, BurnPopup, ForecastDetail, Gantt, LePopup } from './details';
import c from '@/components/fpaCockpit/cockpit.module.css';

export type BoardProps = { d: CockpitDash; open: (spec: PopupSpec) => void; scope: string };
export type Board = { kpis: KpiItem[]; cards: ReactNode };

export const INK = '#1c1c1f';
export const YELLOW = '#e2c524';
export const GREY = '#9a9ca2';
export const RED = '#e0452e';
export const GREEN = '#2f9e6a';

const kpiRow = (d: CockpitDash, label: string): Row | undefined =>
	tileOf(d, 'kpis')?.rows.find((r) => s(r.label) === label);
const k = (d: CockpitDash, label: string, shown?: string, onOpen?: () => void): KpiItem => ({
	label: shown ?? label,
	row: kpiRow(d, label),
	onOpen,
});
const mon = (d: CockpitDash) => monthLabel(d.windows.cur_end ?? '');
const monShort = (d: CockpitDash) => mon(d).slice(0, 3);
const tilesFor = (d: CockpitDash, ...ids: string[]): Tile[] =>
	ids.map((id) => tileOf(d, id)).filter((t): t is Tile => !!t);
const errOf = (d: CockpitDash, id: string) => tileOf(d, id)?.error;

/** a card whose pop-up shows the same widget, enlarged */
function Simple({
	d,
	id,
	open,
	scope,
	span,
	title,
	subtitle,
	render,
	foot,
	extra = [],
}: BoardProps & {
	id: string;
	span?: number;
	title?: string;
	subtitle?: string;
	render: (big: boolean) => ReactNode;
	foot?: ReactNode;
	extra?: string[];
}) {
	const t = tileOf(d, id);
	const ttl = title ?? t?.title ?? id;
	const sub = subtitle ?? t?.subtitle;
	return (
		<Card
			title={ttl}
			subtitle={sub}
			scope={scope}
			span={span}
			error={t ? t.error : 'This tile is not on the dashboard.'}
			onExpand={
				t
					? () =>
							open({
								tileId: id,
								title: ttl,
								subtitle: sub,
								body: <div className={c.widgetBig}>{render(true)}</div>,
								tiles: tilesFor(d, id, ...extra),
							})
					: undefined
			}
			foot={foot}
		>
			{render(false)}
		</Card>
	);
}

// ================================================================================================ Executive Overview

export function Executive(p: BoardProps): Board {
	const { d } = p;
	const trend = rowsOf(d, 'trend');
	const trendChart = (big: boolean) => (
		<>
			<LineChart
				height={big ? 320 : 170}
				compact={!big}
				today={d.windows.cur_end?.slice(0, 8) + '01'}
				series={[
					{
						name: 'Actual',
						points: seriesOf(trend, 'Actual'),
						color: YELLOW,
						area: true,
					},
					{
						name: 'Budget',
						points: seriesOf(trend, 'Budget'),
						color: GREY,
						dashed: true,
					},
					{
						name: 'Latest estimate',
						points: seriesOf(trend, 'Latest estimate'),
						color: RED,
						dashed: true,
					},
				]}
			/>
			{big && <MonthTable rows={trend} series={['Actual', 'Budget', 'Latest estimate']} />}
		</>
	);
	return {
		kpis: [
			k(d, 'EBITDA'),
			k(d, 'Revenue'),
			k(d, 'Opex'),
			{
				...k(d, 'EBITDA vs budget'),
				row: deltaRow(
					kpiRow(d, 'EBITDA vs budget'),
					'EBITDA minus its budget for the period',
				),
			},
			k(d, 'EBITDA latest estimate, FY', 'EBITDA latest estimate · FY'),
			k(d, 'Capex'),
			k(d, 'Change requests pending'),
		],
		cards: (
			<>
				<Simple {...p} id="trend" span={2} render={trendChart} />
				<Simple
					{...p}
					id="bridge"
					render={() => <Waterfall rows={rowsOf(d, 'bridge')} f="number" />}
				/>
				<Simple
					{...p}
					id="by_entity"
					render={() => (
						<BarRows
							colorBySign
							signedValues
							rows={rowsOf(d, 'by_entity').map((r) => ({
								label: s(r.label),
								value: n(r.value),
								sub: `actual ${fmt(r.current)}`,
							}))}
						/>
					)}
				/>
				<Simple
					{...p}
					id="heat"
					span={2}
					render={() => <Heat rows={rowsOf(d, 'heat')} />}
				/>
				<Simple
					{...p}
					id="og"
					render={() => (
						<BarRows
							f="number1"
							rows={rowsOf(d, 'og').map((r) => ({
								label: s(r.asset),
								value: n(r.actual),
								sub: `plan ${fmt(r.plan, 'number1')} ${s(r.unit)} · ${signed((n(r.gap) ?? 0) * 100, 'number1')}%`,
							}))}
							tick={(i) => {
								const r = rowsOf(d, 'og')[i];
								const max = Math.max(
									...rowsOf(d, 'og').map((x) => Math.abs(n(x.actual) ?? 0)),
								);
								return max ? (n(r.plan) ?? 0) / max : null;
							}}
						/>
					)}
				/>
				<Simple
					{...p}
					id="cycle"
					render={() => (
						<div>
							{rowsOf(d, 'cycle').map((r, i) => (
								<div key={i} className={c.listItem}>
									<span>
										{s(r.process)}
										<div className={c.small}>
											{fmt(r.done)} of {fmt(r.steps)} steps
										</div>
									</span>
									<StatusPill status={s(r.status)} />
								</div>
							))}
						</div>
					)}
				/>
			</>
		),
	};
}

/** a KPI row compared with a budget held in its prev column: shown as the difference, the arithmetic in its sub line */
function deltaRow(r: Row | undefined, how: string): Row | undefined {
	if (!r) return r;
	const v = n(r.value);
	const b = n(r.prev);
	if (v === null || b === null) return r;
	return { ...r, value: v - b, prev: null, how, sub: `${fmt(v)} vs ${fmt(b)}` };
}

function Heat({ rows }: { rows: Row[] }) {
	const cols = Array.from(new Set(rows.map((r) => s(r.col)))).sort();
	const names = Array.from(new Set(rows.map((r) => s(r.row))));
	if (!rows.length) return <p className={c.empty}>No rows for this period.</p>;
	return (
		<table className={c.table}>
			<thead>
				<tr>
					<th>Entity</th>
					{cols.map((x) => (
						<th key={x} className={c.num}>
							{monthLabel(x).slice(0, 3)}
						</th>
					))}
				</tr>
			</thead>
			<tbody>
				{names.map((nm) => (
					<tr key={nm}>
						<td>{nm}</td>
						{cols.map((x) => {
							const v = n(rows.find((r) => s(r.row) === nm && s(r.col) === x)?.value);
							const a = Math.min(1, Math.abs(v ?? 0) / 0.08);
							return (
								<td
									key={x}
									className={c.num}
									style={{
										background:
											v === null
												? undefined
												: v >= 0
													? `rgba(47,158,106,${0.1 + a * 0.35})`
													: `rgba(224,69,46,${0.1 + a * 0.35})`,
									}}
								>
									{v === null ? '—' : `${signed(v * 100, 'number1')}%`}
								</td>
							);
						})}
					</tr>
				))}
			</tbody>
		</table>
	);
}

function MonthTable({ rows, series, f = 'number' }: { rows: Row[]; series: string[]; f?: Fmt }) {
	const xs = Array.from(new Set(rows.map((r) => s(r.x).slice(0, 10)))).sort();
	return (
		<div style={{ marginTop: 12, maxHeight: 260, overflow: 'auto' }}>
			<table className={c.table}>
				<thead>
					<tr>
						<th>Month</th>
						{series.map((x) => (
							<th key={x} className={c.num}>
								{x}
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{xs.map((x) => (
						<tr key={x}>
							<td>{monthLabel(x)}</td>
							{series.map((nm) => (
								<td key={nm} className={c.num}>
									{fmt(
										rows.find(
											(r) => s(r.x).slice(0, 10) === x && s(r.series) === nm,
										)?.value ?? null,
										f,
									)}
								</td>
							))}
						</tr>
					))}
				</tbody>
			</table>
		</div>
	);
}

// ================================================================================================ Performance & Variance

function VarianceTree({ rows }: { rows: Row[] }) {
	const [openE, setOpenE] = useState<string | null>(null);
	const ents = Array.from(new Set(rows.map((r) => s(r.entity))));
	const total = rows.reduce((a, r) => a + (n(r.variance) ?? 0), 0);
	const byE = (e: string) => rows.filter((r) => s(r.entity) === e);
	const line = (label: ReactNode, v: number, strong = false, key?: string) => (
		<div key={key} className={c.barRow} style={{ gridTemplateColumns: 'minmax(0,1fr) auto' }}>
			<span className={strong ? c.strong : undefined}>{label}</span>
			<span className={`${c.barValue} ${tone(v)}`}>{signed(v)}</span>
		</div>
	);
	if (!rows.length) return <p className={c.empty}>No rows for this period.</p>;
	return (
		<div className={c.rows}>
			{line('▾ EBITDA vs budget', total, true)}
			{ents.map((e) => {
				const v = byE(e).reduce((a, r) => a + (n(r.variance) ?? 0), 0);
				return (
					<Fragment key={e}>
						{line(
							<button
								type="button"
								className={c.treeBtn}
								onClick={() => setOpenE(openE === e ? null : e)}
								aria-expanded={openE === e}
							>
								{openE === e ? '▾' : '▸'} {e}
							</button>,
							v,
						)}
						{openE === e &&
							byE(e).map((r, i) =>
								line(
									<span style={{ paddingLeft: 22 }}>{s(r.line)}</span>,
									n(r.variance) ?? 0,
									false,
									`${e}${i}`,
								),
							)}
					</Fragment>
				);
			})}
			<p className={c.note}>
				Actual minus budget per entity and P&amp;L line; the total is their sum.
			</p>
		</div>
	);
}

export function Performance(p: BoardProps): Board {
	const { d, open } = p;
	const m = kpiRow(d, 'Actual vs budget, last month');
	const decompSub = m
		? `EBITDA ${s(m.sub).replace(' vs ', ' vs budget ')} (${signed(m.value)})`
		: undefined;
	const trend = rowsOf(d, 'trend');
	const full = rowsOf(d, 'trend_full');
	const names = Array.from(new Set(full.map((r) => s(r.series))));
	const budName = names.find((x) => x.startsWith('Budget')) ?? 'Budget';
	const leName = names.find((x) => x.startsWith('Latest estimate')) ?? 'Latest estimate';
	const priorName = names.find((x) => /^Actual \d{4}$/.test(x)) ?? 'Actual a year earlier';
	const today = (d.windows.cur_end ?? '').slice(0, 8) + '01';
	const fullChart = (
		<>
			<LineChart
				height={320}
				today={today}
				series={[
					{ name: 'Actual', points: seriesOf(full, 'Actual'), color: YELLOW, area: true },
					{
						name: 'Forecast (engine)',
						points: [
							...seriesOf(full, 'Actual').slice(-1),
							...seriesOf(full, 'Forecast (engine)'),
						],
						color: RED,
						dashed: true,
						width: 2.2,
					},
					{ name: budName, points: seriesOf(full, budName), color: GREY, dashed: true },
					{ name: leName, points: seriesOf(full, leName), color: INK, dashed: true },
					{
						name: priorName,
						points: seriesOf(full, priorName),
						color: '#5f8fa8',
						dashed: true,
					},
				]}
			/>
			<MonthTable
				rows={full}
				series={['Actual', 'Forecast (engine)', budName, leName, priorName]}
			/>
		</>
	);
	const decompBig = (
		<>
			<Waterfall rows={rowsOf(d, 'decomp')} f="number" />
			<Table
				rows={rowsOf(d, 'decomp')}
				cols={[
					{ key: 'step', label: 'Step' },
					{
						key: 'value',
						label: 'USD m',
						render: (r) => (s(r.kind) === 'delta' ? signed(r.value) : fmt(r.value)),
						num: true,
					},
				]}
			/>
		</>
	);
	return {
		kpis: [
			k(d, 'Actual vs budget, last month', `Actual vs budget · ${monShort(d)}`),
			k(d, 'Actual vs budget, period', `Actual vs budget · ${d.period_label} ${monShort(d)}`),
			k(d, 'Material variances'),
			k(d, 'Without accepted commentary'),
			k(d, 'Anomalies flagged'),
		],
		cards: (
			<>
				<Simple
					{...p}
					id="tree"
					title="Variance tree"
					subtitle={`${d.period_label} to ${mon(d)}, EBITDA actual minus budget, USD m`}
					render={() => <VarianceTree rows={rowsOf(d, 'tree')} />}
				/>
				<Simple
					{...p}
					id="decomp"
					title={`${monShort(d)} decomposition`}
					subtitle={decompSub}
					render={(big) =>
						big ? decompBig : <Waterfall rows={rowsOf(d, 'decomp')} f="number" />
					}
					foot={
						<button
							type="button"
							className={c.link}
							onClick={() =>
								open({
									tileId: 'decomp',
									title: `${monShort(d)} decomposition`,
									subtitle: decompSub,
									body: <div className={c.widgetBig}>{decompBig}</div>,
									tiles: tilesFor(d, 'decomp'),
								})
							}
						>
							Variance detail
						</button>
					}
				/>
				<Card
					title="EBITDA by month"
					subtitle="Budget vs actual, USD m"
					scope={p.scope}
					error={errOf(d, 'trend')}
					onExpand={() =>
						open({
							tileId: 'trend',
							title: 'EBITDA by month',
							subtitle: 'Budget vs actual, USD m',
							body: <div className={c.widgetBig}>{fullChart}</div>,
							tiles: tilesFor(d, 'trend', 'trend_full'),
						})
					}
				>
					<LineChart
						height={150}
						compact
						series={[
							{
								name: 'Actual',
								points: seriesOf(trend, 'Actual'),
								color: YELLOW,
								area: true,
							},
							{
								name: 'Budget',
								points: seriesOf(trend, 'Budget'),
								color: GREY,
								dashed: true,
							},
						]}
					/>
				</Card>
				<Simple
					{...p}
					id="unit"
					render={() => {
						const rows = rowsOf(d, 'unit');
						const max = Math.max(
							1e-9,
							...rows.flatMap((r) => [n(r.actual) ?? 0, n(r.plan) ?? 0]),
						);
						return (
							<>
								<div className={c.sectionLabel} style={{ marginTop: 0 }}>
									Upstream · lifting cost per boe by field, USD/boe
								</div>
								<BarRows
									f="number2"
									rows={rows.map((r) => ({
										label: s(r.field),
										value: n(r.actual),
										sub: `plan ${fmt(r.plan, 'number2')}`,
									}))}
									tick={(i) => (n(rows[i].plan) ?? 0) / max}
								/>
								<p className={c.note}>Bar: actual; red marker: plan.</p>
							</>
						);
					}}
				/>
				<Simple
					{...p}
					id="anom"
					span={2}
					render={() => (
						<Table
							rows={rowsOf(d, 'anom')}
							cols={[
								{
									key: 'flag_id',
									label: 'ID',
									render: (r) => <b>{s(r.flag_id)}</b>,
								},
								{ key: 'flag_description', label: 'Finding' },
								{ key: 'amount_usd_m', label: 'USD m', f: 'number1' },
								{ key: 'risk_score', label: 'Risk', f: 'number2' },
								{ key: 'suggested_action', label: 'Suggested fix' },
							]}
						/>
					)}
				/>
				<Simple
					{...p}
					id="commentary"
					render={() => (
						<div>
							{rowsOf(d, 'commentary').map((r, i) => (
								<div key={i} className={c.listItem} style={{ display: 'block' }}>
									<div>
										{s(r.variance_line)}{' '}
										<span className={tone(r.amount_usd_m)}>
											{signed(r.amount_usd_m)}
										</span>
									</div>
									<div
										className={c.small}
										style={{
											fontStyle:
												s(r.status) === 'Accepted' ? 'normal' : 'italic',
										}}
									>
										{s(r.text)}
									</div>
									{s(r.status) !== 'Accepted' && (
										<StatusPill status={s(r.status)} />
									)}
								</div>
							))}
						</div>
					)}
				/>
			</>
		),
	};
}

// ================================================================================================ Forecast & Outlook

export function Forecast(p: BoardProps): Board {
	const { d, open } = p;
	const [mode, setMode] = useState<'budget' | 'actual'>('budget');
	const split = rowsOf(d, 'le_split')[0];
	const gap = split ? (n(split.le_fy) ?? 0) - (n(split.budget_fy) ?? 0) : null;
	const outlook = rowsOf(d, 'outlook');
	const today = (d.windows.cur_end ?? '').slice(0, 8) + '01';
	const lastAct = seriesOf(outlook, 'Actual').slice(-1);
	const leSpec = (): PopupSpec => ({
		tileId: 'outlook',
		title: `EBITDA · latest estimate (LE) FY${String(d.windows.cur_end ?? '').slice(2, 4)} · USD m`,
		subtitle: split
			? `${s(split.le_name)} (actuals to ${s(split.last_closed)} + estimate) · ${signed(((n(split.le_fy) ?? 0) / (n(split.budget_fy) || 1) - 1) * 100, 'number1')}% vs budget`
			: undefined,
		body: <LePopup d={d} />,
		tiles: tilesFor(d, 'outlook', 'le_split', 'le_month', 'le_entity', 'le_region'),
	});
	const metrics = rowsOf(d, 'by_metric');
	const detail = (metric: string) =>
		open({
			tileId: 'by_metric',
			title: `Forecast detail · ${metric}`,
			subtitle: `${s(metrics.find((r) => s(r.metric) === metric)?.unit)} · ${split ? `${s(split.first_open)} to ${s(split.last_month)} · actuals to ${s(split.last_closed)}` : ''} · choose a forecast, then a tab`,
			wide: true,
			body: <ForecastDetail d={d} metric={metric} />,
			tiles: tilesFor(
				d,
				'by_metric',
				'fd_candidates',
				'fd_series',
				'fd_drivers',
				'fd_driver_series',
				'fd_backtest',
				'fd_lineage',
			),
		});
	const metricTable = (big: boolean) => (
		<Table
			rows={metrics}
			cols={[
				{
					key: 'metric',
					label: 'Metric',
					render: (r) => (
						<button
							type="button"
							className={c.treeBtn}
							onClick={() => detail(s(r.metric))}
							title="Candidates, drivers and back-test"
						>
							<b>{s(r.metric)}</b> <span className={c.small}>({s(r.unit)})</span>
						</button>
					),
				},
				{ key: 'forecast', label: 'Promoted forecast', f: 'number1' },
				{ key: 'model', label: 'Model' },
				{
					key: 'accuracy',
					label: 'Accuracy',
					render: (r) => `${fmt(r.accuracy, 'number2')}%`,
					num: true,
				},
				{ key: 'best', label: 'vs. best candidate', num: true },
				{
					key: 'plan',
					label: 'vs. plan',
					num: true,
					render: (r) =>
						n(r.plan) === null ? (
							'—'
						) : (
							<>
								{fmt(r.plan)}{' '}
								<span className={tone((n(r.forecast) ?? 0) - (n(r.plan) ?? 0))}>
									{signed(
										((n(r.forecast) ?? 0) / (n(r.plan) || 1) - 1) * 100,
										'number2',
									)}
									%
								</span>
							</>
						),
				},
				...(big
					? [
							{
								key: 'prior',
								label: 'vs. prior year',
								num: true,
								render: (r: Row) =>
									n(r.prior) === null ? (
										'—'
									) : (
										<>
											{fmt(
												r.prior,
												s(r.unit) === 'kboe/d' ? 'number1' : 'number',
											)}{' '}
											<span
												className={tone(
													(n(r.forecast) ?? 0) - (n(r.prior) ?? 0),
												)}
											>
												{signed(
													((n(r.forecast) ?? 0) / (n(r.prior) || 1) - 1) *
														100,
													'number2',
												)}
												%
											</span>
										</>
									),
							},
						]
					: []),
			]}
		/>
	);
	const outlookSeries: Series[] =
		mode === 'budget'
			? [
					{
						name: 'Actual',
						points: seriesOf(outlook, 'Actual'),
						color: YELLOW,
						area: true,
					},
					{
						name: 'Latest estimate',
						points: [...lastAct, ...seriesOf(outlook, 'Latest estimate')],
						color: RED,
						dashed: true,
					},
					{
						name: 'Budget',
						points: seriesOf(outlook, 'Budget'),
						color: GREY,
						dashed: true,
					},
				]
			: [
					{
						name: 'Actual',
						points: seriesOf(outlook, 'Actual'),
						color: YELLOW,
						area: true,
					},
					{
						name: 'Latest estimate',
						points: [...lastAct, ...seriesOf(outlook, 'Latest estimate')],
						color: RED,
						dashed: true,
					},
					{
						name: 'Approved forecast',
						points: [...lastAct, ...seriesOf(outlook, 'Approved forecast')],
						color: INK,
						dashed: true,
					},
				];
	return {
		kpis: [
			k(d, 'EBITDA latest estimate, FY', 'EBITDA · latest estimate (LE) FY · USD m', () =>
				open(leSpec()),
			),
			k(d, 'Latest estimate vs budget', 'Latest estimate vs budget · USD m'),
			k(d, 'This estimate vs the last', "This month's estimate vs last month's"),
			k(d, 'Forecast accuracy', 'Forecast accuracy · error (WAPE)'),
			k(d, 'Reforecast trigger'),
			k(d, 'EBITDA range P10–P90', 'EBITDA range · P10 to P90 · USD m'),
		],
		cards: (
			<>
				<Card
					title="Forecast vs budget · EBITDA FY"
					subtitle={`Actual for closed months, ${split ? s(split.le_name) : 'the latest estimate'} for the rest, against the budget · USD m`}
					scope={split ? `${s(split.le_name)} vs ${s(split.bud_name)}` : p.scope}
					span={2}
					error={errOf(d, 'outlook')}
					onExpand={() => open(leSpec())}
				>
					<div
						style={{
							display: 'flex',
							justifyContent: 'space-between',
							alignItems: 'center',
							gap: 10,
							flexWrap: 'wrap',
						}}
					>
						<div className={c.toggle}>
							<button
								type="button"
								aria-pressed={mode === 'budget'}
								onClick={() => setMode('budget')}
							>
								Vs budget
							</button>
							<button
								type="button"
								aria-pressed={mode === 'actual'}
								onClick={() => setMode('actual')}
							>
								Vs actual
							</button>
						</div>
						{gap !== null && (
							<span className={c.small} title="latest estimate FY minus budget FY">
								Full-year gap{' '}
								<b className={tone(gap)} style={{ fontSize: 14 }}>
									{gap >= 0 ? 'Surplus' : 'Shortfall'} {signed(gap)}
								</b>
							</span>
						)}
					</div>
					<LineChart height={150} today={today} series={outlookSeries} />
				</Card>
				<Card
					title="Forecasts by metric"
					subtitle={`${split ? `${s(split.first_open)} to ${s(split.last_month)}` : 'Open months'} · promoted forecast per metric · select a metric for candidates, drivers and back-test`}
					scope={p.scope}
					span={2}
					error={errOf(d, 'by_metric')}
					onExpand={() =>
						open({
							tileId: 'by_metric',
							title: 'Forecasts by metric',
							subtitle: `${split ? `${s(split.first_open)} to ${s(split.last_month)}` : 'Open months'} · promoted forecast per metric · select a metric for candidates, drivers and back-test`,
							body: (
								<div className={c.widgetBig}>
									{metricTable(true)}
									<p className={c.note}>
										vs. plan and vs. prior year: forecast ÷ comparison − 1; plan
										is the budget for the same months.
									</p>
								</div>
							),
							tiles: tilesFor(d, 'by_metric'),
						})
					}
				>
					{metricTable(false)}
				</Card>
				<Simple
					{...p}
					id="bridge"
					title={`Forecast bridge · ${split ? '' : ''}last estimate to this one`}
					render={() => <Waterfall rows={rowsOf(d, 'bridge')} f="number" />}
				/>
				<Simple
					{...p}
					id="sensitivity"
					render={() => (
						<BarRows
							rows={rowsOf(d, 'sensitivity').map((r) => ({
								label: s(r.label),
								value: n(r.value),
							}))}
							f="number"
							signedValues={false}
						/>
					)}
				/>
				<Simple
					{...p}
					id="price_cases"
					render={() => (
						<Table
							rows={rowsOf(d, 'price_cases')}
							cols={[
								{ key: 'case_label', label: 'Case' },
								{ key: 'brent_usd_bbl', label: 'Brent', f: 'number1' },
								{ key: 'ebitda_fy_usd_m', label: 'EBITDA', f: 'number' },
								{
									key: 'vs_base_usd_m',
									label: 'vs base',
									num: true,
									render: (r) => (
										<span className={tone(r.vs_base_usd_m)}>
											{signed(r.vs_base_usd_m)}
										</span>
									),
								},
							]}
						/>
					)}
				/>
				<Simple
					{...p}
					id="accuracy"
					render={(big) => (
						<LineChart
							height={big ? 280 : 150}
							compact={!big}
							f="number1"
							series={[
								{
									name: 'WAPE %',
									points: seriesOf(rowsOf(d, 'accuracy'), 'WAPE'),
									color: YELLOW,
									area: true,
								},
							]}
						/>
					)}
				/>
				<Simple
					{...p}
					id="phasing"
					span={2}
					render={() => (
						<Columns
							rows={rowsOf(d, 'phasing')}
							f="number"
							better="down"
							prevLabel="budget"
						/>
					)}
				/>
			</>
		),
	};
}

// ================================================================================================ Scenario Planning

export function Scenarios(): Board {
	return {
		// the reference screen (photo 07) has no KPI strip: the drivers' own values sit on the sliders. The kpis tile
		// stays in the YAML and feeds All dashboards.
		kpis: [],
		cards: (
			<div style={{ gridColumn: '1 / -1' }}>
				<ScenarioPanel />
			</div>
		),
	};
}

// ================================================================================================ Budget Control

export function BudgetControl(p: BoardProps): Board {
	const { d, open } = p;
	const burn = rowsOf(d, 'burn');
	const risk = burn.filter((r) => s(r.runs_out) !== 'Not this year');
	const first = burn[0];
	const burnSpec = (code?: string): PopupSpec => ({
		tileId: 'burn',
		title: 'Budget burn-down',
		subtitle: `Remaining budget per code · last-3-month run-rate · ${mon(d)}`,
		wide: true,
		body: <BurnPopup d={d} initial={code ?? s(first?.code)} />,
		tiles: tilesFor(d, 'burn', 'burn_monthly', 'cr_lines'),
	});
	const budgetSpec = (): PopupSpec => ({
		tileId: 'kpis',
		title: `Budget FY${String(d.windows.cur_end ?? '').slice(2, 4)} · USD m`,
		subtitle: s(kpiRow(d, 'Budget')?.sub),
		body: <BudgetFigures d={d} />,
		tiles: tilesFor(d, 'kpis', 'budget_split'),
	});
	const pool = rowsOf(d, 'pool');
	const sum = (k2: string) => pool.reduce((a, r) => a + (n(r[k2]) ?? 0), 0);
	const approved = sum('approved');
	const usedPending = sum('used') + sum('pending');
	const reserve = sum('balance') - sum('headroom');
	return {
		kpis: [
			k(d, 'Budget', `Budget FY · USD m`, () => open(budgetSpec())),
			k(d, 'Actual spend', 'Actual spend YTD · USD m'),
			k(d, 'Open commitments', 'Commitments (PRs and POs) · USD m'),
			k(d, 'Available now', 'Available now · USD m'),
			k(d, 'Budget codes over budget'),
			k(d, 'Contingency balance'),
			k(d, 'Change requests pending', 'Budget change requests pending'),
		],
		cards: (
			<>
				<Card
					title="Budget burn-down"
					subtitle={`Remaining budget per code · last-3-month run-rate · ${mon(d)}`}
					scope={p.scope}
					span={2}
					error={errOf(d, 'burn')}
					onExpand={() => open(burnSpec())}
				>
					<div className={c.two}>
						<div style={{ minWidth: 0 }}>
							{first && (
								<div style={{ fontSize: 12, marginBottom: 4 }}>
									<b>{s(first.code)}</b>{' '}
									<span className={c.small}>{s(first.name)}</span>{' '}
									<span className={c.small}>
										spent {fmt(first.spent, 'number1')} of{' '}
										{fmt(first.budget, 'number1')}
									</span>{' '}
									<b className={tone(first.gap)}>
										{(n(first.gap) ?? 0) < 0 ? 'Over' : 'Within'}{' '}
										{fmt(Math.abs(n(first.gap) ?? 0), 'number1')}
									</b>{' '}
									<span className={c.small}>
										{s(first.runs_out) === 'Not this year'
											? 'not this year'
											: `runs out ${s(first.runs_out)}`}
									</span>
								</div>
							)}
							{first && <BurnChart d={d} code={s(first.code)} height={150} compact />}
						</div>
						<div style={{ minWidth: 0 }}>
							<div className={c.sectionLabel} style={{ marginTop: 0 }}>
								Run-out risk · {risk.length} of {burn.length}
							</div>
							{risk.map((r) => (
								<button
									key={s(r.code)}
									type="button"
									className={`${c.listItem} ${c.treeBtn}`}
									style={{ width: '100%' }}
									onClick={() => open(burnSpec(s(r.code)))}
								>
									<span>{s(r.code)}</span>
									<span>
										<span className={`${c.pill} ${c.pillBad}`}>
											Out {s(r.runs_out).slice(0, 3)}
										</span>{' '}
										<span className={tone(r.gap)}>
											{signed(r.gap, 'number1')}
										</span>
									</span>
								</button>
							))}
						</div>
					</div>
				</Card>
				<Simple
					{...p}
					id="projects"
					span={2}
					render={() => (
						<Table
							rows={rowsOf(d, 'projects')}
							cols={[
								{
									key: 'afe',
									label: 'Project',
									render: (r) => (
										<span>
											{s(r.afe).split(' · ')[0]}
											<div className={c.small}>
												{s(r.afe).split(' · ')[1]}
											</div>
										</span>
									),
								},
								{ key: 'budget', label: 'Budget', f: 'number1' },
								{
									key: 'spent_pct',
									label: '% spent · complete',
									render: (r) => (
										<span
											style={{
												display: 'flex',
												gap: 8,
												alignItems: 'center',
												justifyContent: 'flex-end',
											}}
										>
											<span className={c.barTrack} style={{ width: 70 }}>
												<span
													className={c.barFill}
													style={{
														width: `${Math.min(100, (n(r.spent_pct) ?? 0) * 100)}%`,
														background: YELLOW,
													}}
												/>
												<span
													className={c.barTick}
													style={{
														left: `${Math.min(100, (n(r.complete_pct) ?? 0) * 100)}%`,
														background: INK,
													}}
												/>
											</span>
											{fmt((n(r.spent_pct) ?? 0) * 100)}% ·{' '}
											{fmt((n(r.complete_pct) ?? 0) * 100)}%
										</span>
									),
									num: true,
								},
								{
									key: 'status',
									label: 'Status',
									render: (r) => <StatusPill status={s(r.status)} />,
								},
							]}
						/>
					)}
				/>
				<Simple
					{...p}
					id="commitments"
					render={() => (
						<>
							<div style={{ fontSize: 26, marginBottom: 2 }}>
								{fmt(kpiRow(d, 'Open commitments')?.value, 'number1')}
							</div>
							<div className={c.small} style={{ marginBottom: 10 }}>
								open commitments in scope · the largest lines below
							</div>
							<BarRows
								f="number1"
								rows={rowsOf(d, 'commitments').map((r) => ({
									label: s(r.label),
									value: n(r.value),
								}))}
							/>
						</>
					)}
				/>
				<Simple
					{...p}
					id="requests"
					render={() => (
						<div>
							{rowsOf(d, 'requests').map((r) => (
								<div key={s(r.request_id)} className={c.listItem}>
									<span>
										{s(r.request_id)} {s(r.request_type)}
										<div className={c.small}>{s(r.approval_route)}</div>
									</span>
									<span style={{ textAlign: 'right' }}>
										{fmt(r.amount_usd_m, 'number1')}{' '}
										<StatusPill status={s(r.request_status)} />
									</span>
								</div>
							))}
						</div>
					)}
				/>
				<Simple
					{...p}
					id="pool"
					render={(big) => (
						<>
							<div style={{ display: 'flex', gap: 14, alignItems: 'center' }}>
								<Ring
									share={approved ? usedPending / approved : 0}
									label={
										approved ? `${fmt((usedPending / approved) * 100)}%` : '—'
									}
								/>
								<div>
									<div style={{ fontSize: 22 }}>
										{fmt(sum('balance'))}{' '}
										<span className={c.small}>balance</span>
									</div>
									<div className={c.small}>
										Minimum reserve {fmt(reserve)} · headroom{' '}
										{fmt(sum('headroom'))}
									</div>
								</div>
							</div>
							<p className={c.note}>
								Ring: (used + pending) ÷ approved, all entities in scope. Balance =
								approved − used − pending.
							</p>
							<BarRows
								rows={[
									{ label: 'Used', value: sum('used') },
									{ label: 'Pending', value: sum('pending') },
								]}
							/>
							{big && (
								<Table
									rows={pool}
									cols={[
										{ key: 'entity', label: 'Entity' },
										{ key: 'approved', label: 'Approved', f: 'number' },
										{ key: 'used', label: 'Used', f: 'number' },
										{ key: 'pending', label: 'Pending', f: 'number' },
										{ key: 'balance', label: 'Balance', f: 'number' },
										{ key: 'headroom', label: 'Headroom', f: 'number' },
									]}
								/>
							)}
						</>
					)}
				/>
				<Simple
					{...p}
					id="moves"
					render={() => (
						<div>
							{rowsOf(d, 'moves').map((r, i) => (
								<div key={i} className={c.listItem}>
									<span>
										{s(r.move)}
										<div className={c.small}>{s(r.match_basis)}</div>
									</span>
									<span className={c.num}>
										{fmt(r.amount_usd_m, 'number1')} ·{' '}
										{fmt(r.match_confidence, 'number2')}
									</span>
								</div>
							))}
						</div>
					)}
				/>
			</>
		),
	};
}

// ================================================================================================ Cycle & Process Control

export function Cycle(p: BoardProps): Board {
	const { d, open } = p;
	const g = rowsOf(d, 'gantt');
	const today = s(g[0]?.today);
	const month = today
		? new Date(`${today}T00:00:00Z`).toLocaleString('en', { month: 'long', timeZone: 'UTC' })
		: '';
	const ganttSpec = (): PopupSpec => ({
		tileId: 'active',
		title: `Active cycles · ${month}`,
		subtitle: `Steps done per cycle · today ${today}`,
		wide: true,
		body: <Gantt d={d} />,
		tiles: tilesFor(d, 'active', 'gantt'),
	});
	return {
		kpis: [
			k(d, 'Open steps', 'Open tasks'),
			k(d, 'Overdue'),
			k(d, 'Approvals pending'),
			k(d, 'Close cycle time'),
			k(d, 'Returned items'),
		],
		cards: (
			<>
				<Card
					title={`Active cycles · ${month}`}
					subtitle={`Steps done per cycle · today ${today}`}
					scope={p.scope}
					error={errOf(d, 'active')}
					onExpand={() => open(ganttSpec())}
				>
					{rowsOf(d, 'active').map((r, i) => {
						const [done, , nn] = s(r.progress).split(' ');
						const share = (n(done) ?? 0) / (n(nn) || 1);
						return (
							<div key={i} style={{ marginBottom: 10, fontSize: 12 }}>
								<div
									style={{
										display: 'flex',
										justifyContent: 'space-between',
										gap: 8,
									}}
								>
									<span className={c.barLabel}>{s(r.process)}</span>
									<StatusPill status={s(r.status)} />
								</div>
								<div className={c.barTrack} style={{ margin: '4px 0' }}>
									<span
										className={c.barFill}
										style={{ width: `${share * 100}%` }}
									/>
								</div>
								<div className={c.small}>
									{s(r.progress)} · {s(r.current)} {s(r.owner)}
								</div>
							</div>
						);
					})}
				</Card>
				<Simple
					{...p}
					id="bottlenecks"
					render={() => (
						<BarRows
							rows={rowsOf(d, 'bottlenecks').map((r) => ({
								label: s(r.label),
								value: n(r.value),
							}))}
						/>
					)}
				/>
				<Simple
					{...p}
					id="ageing"
					render={() => (
						<BarRows
							rows={rowsOf(d, 'ageing').map((r) => ({
								label: s(r.label),
								value: n(r.value),
							}))}
						/>
					)}
				/>
				<Simple
					{...p}
					id="due"
					render={() => (
						<div>
							{rowsOf(d, 'due').map((r, i) => (
								<div key={i} className={c.listItem}>
									<span>
										{s(r.step)} · {s(r.process)}
										<div className={c.small}>
											due {s(r.due_on)} · {s(r.status).toLowerCase()}
										</div>
									</span>
								</div>
							))}
						</div>
					)}
				/>
				<Simple
					{...p}
					id="afe_cycles"
					render={() => (
						<div>
							{rowsOf(d, 'afe_cycles').map((r, i) => (
								<div key={i} className={c.listItem}>
									<span>
										{s(r.item)}
										<div className={c.small}>
											{fmt(r.amount, 'number1')} USD m
										</div>
									</span>
									<StatusPill status={s(r.status)} />
								</div>
							))}
						</div>
					)}
				/>
				<Simple
					{...p}
					id="commentary"
					render={() => (
						<BarRows
							rows={rowsOf(d, 'commentary').map((r) => ({
								label: s(r.label),
								value: n(r.value),
							}))}
						/>
					)}
				/>
				<Simple
					{...p}
					id="versions"
					render={() => (
						<div>
							{rowsOf(d, 'versions').map((r, i) => (
								<div key={i} className={c.listItem}>
									<span>
										{s(r.version_name)}
										<div className={c.small}>
											{s(r.version_type)} · since {s(r.status_date)}
										</div>
									</span>
									<StatusPill status={s(r.status)} />
								</div>
							))}
						</div>
					)}
				/>
			</>
		),
	};
}

// ================================================================================================ Data & Configuration

export function DataConfig(p: BoardProps): Board {
	const { d } = p;
	const map = rowsOf(d, 'mapping');
	const mapped = map.reduce((a, r) => a + (n(r.mapped_records) ?? 0), 0);
	const unmapped = map.reduce((a, r) => a + (n(r.unmapped_records) ?? 0), 0);
	const doa = rowsOf(d, 'doa');
	const types = Array.from(new Set(doa.map((r) => s(r.change_type))));
	const bands = Array.from(new Set(doa.map((r) => s(r.band))));
	return {
		kpis: [
			k(d, 'Last successful load'),
			k(d, 'Source systems', 'Sources current'),
			k(d, 'Unmapped records'),
			k(d, 'Change requests'),
			k(d, 'Flagged postings'),
			k(d, 'AI acceptance rate'),
		],
		cards: (
			<>
				<Simple
					{...p}
					id="integrations"
					render={() => (
						<Table
							rows={rowsOf(d, 'integrations')}
							cols={[
								{ key: 'source_system', label: 'Source' },
								{ key: 'last_load', label: 'Last load' },
								{
									key: 'load_status',
									label: 'State',
									render: (r) => <StatusPill status={s(r.load_status)} />,
								},
							]}
						/>
					)}
				/>
				<Simple
					{...p}
					id="records"
					render={(big) => (
						<LineChart
							height={big ? 300 : 170}
							compact={!big}
							series={[
								{
									name: 'Records',
									points: seriesOf(rowsOf(d, 'records'), 'Records'),
									color: YELLOW,
									area: true,
								},
							]}
						/>
					)}
				/>
				<Simple
					{...p}
					id="success"
					render={() => (
						<BarRows
							f="pct"
							rows={rowsOf(d, 'success').map((r) => ({
								label: s(r.label),
								value: n(r.value),
							}))}
						/>
					)}
				/>
				<Simple
					{...p}
					id="mapping"
					render={() => (
						<>
							<div style={{ display: 'flex', gap: 14, alignItems: 'center' }}>
								<Ring
									share={mapped / (mapped + unmapped || 1)}
									label={`${fmt((mapped / (mapped + unmapped || 1)) * 100, 'number1')}%`}
								/>
								<div>
									<div style={{ fontSize: 20 }}>
										{fmt(mapped / (mapped + unmapped || 1), 'pct2')}
									</div>
									<div className={c.small}>
										records mapped · {fmt(unmapped)} not mapped
									</div>
								</div>
							</div>
							<p className={c.note}>Mapped ÷ (mapped + not mapped), all rules.</p>
							<Table
								rows={map}
								cols={[
									{ key: 'rule_name', label: 'Rule' },
									{ key: 'unmapped_records', label: 'Not mapped', f: 'number' },
								]}
							/>
						</>
					)}
				/>
				<Card
					title="Connected databases"
					subtitle="The warehouse and its source systems in the catalog"
					scope={p.scope}
				>
					<EmptySlot
						what="The catalog's databases and their table counts."
						why="They are not exposed to this module's data contract."
					/>
				</Card>
				<Simple
					{...p}
					id="requests"
					render={() => (
						<Table
							rows={rowsOf(d, 'requests')}
							cols={[
								{ key: 'request_id', label: 'Request' },
								{ key: 'amount_usd_m', label: 'USD m', f: 'number1' },
								{
									key: 'request_status',
									label: 'Status',
									render: (r) => <StatusPill status={s(r.request_status)} />,
								},
							]}
						/>
					)}
				/>
				<Simple
					{...p}
					id="doa"
					render={() => (
						<table className={c.table}>
							<thead>
								<tr>
									<th>Change type</th>
									{bands.map((b) => (
										<th key={b}>{b}</th>
									))}
								</tr>
							</thead>
							<tbody>
								{types.map((t) => (
									<tr key={t}>
										<td>{t}</td>
										{bands.map((b) => (
											<td key={b}>
												{s(
													doa.find(
														(r) =>
															s(r.change_type) === t &&
															s(r.band) === b,
													)?.approver_role,
												) || '—'}
											</td>
										))}
									</tr>
								))}
							</tbody>
						</table>
					)}
				/>
				<Card
					title="Agent registry"
					subtitle="Registered agents · runs in the last 30 days"
					scope={p.scope}
				>
					<EmptySlot
						what="The agents and their runs."
						why="The agent registry is not part of this module's data contract yet."
					/>
				</Card>
				<Card
					title="Thresholds and drivers"
					subtitle="Materiality thresholds and planning drivers"
					scope={p.scope}
				>
					<EmptySlot
						what="The thresholds and drivers in force."
						why="This module has no thresholds or drivers in its settings yet."
					/>
				</Card>
				<Simple
					{...p}
					id="flags"
					span={2}
					render={() => (
						<Table
							rows={rowsOf(d, 'flags')}
							cols={[
								{
									key: 'flag_id',
									label: 'ID',
									render: (r) => <b>{s(r.flag_id)}</b>,
								},
								{ key: 'flag_description', label: 'Finding' },
								{ key: 'amount_usd_m', label: 'USD m', f: 'number1' },
								{ key: 'risk_score', label: 'Risk', f: 'number2' },
							]}
						/>
					)}
				/>
			</>
		),
	};
}

export const BOARDS: Record<string, (p: BoardProps) => Board> = {
	'fpa-executive': Executive,
	'fpa-performance': Performance,
	'fpa-forecast': Forecast,
	'fpa-scenarios': Scenarios,
	'fpa-budget-control': BudgetControl,
	'fpa-cycle': Cycle,
	'fpa-data': DataConfig,
};

/** a dashboard's KPI strip and cards; mounted with key = the dashboard id, so each board's hooks keep their order */
export function BoardView({ id, ...p }: BoardProps & { id: string }) {
	const b = BOARDS[id]?.(p);
	if (!b) return <p className={c.empty}>This dashboard has no cockpit layout.</p>;
	return (
		<>
			{b.kpis.length > 0 && <KpiStrip items={b.kpis} />}
			<div className={c.grid}>{b.cards}</div>
		</>
	);
}
