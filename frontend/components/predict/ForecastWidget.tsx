'use client';

/* A published forecast as a widget, in one of four forms: a headline figure with its 80% interval, history and forecast
   with bands, a monthly table, or a compact trend. The data is the latest official (approved) forecast run; the
   footer says which version, as of when, and who authorised it. PublishedForecasts shows the widgets an administrator
   published to a place (chat home, dashboards, forecasts) for the signed-in person. */

import { useEffect, useState } from 'react';
import { fmt, monthYear } from '@/components/packs/charts';
import shared from '@/components/packs/packs.module.css';
import { api } from '@/lib/predict/api';
import { ForecastChart } from './ForecastChart';
import styles from './insights.module.css';

export type WidgetData = {
	spec_id: number;
	name: string;
	unit: string | null;
	definition?: string;
	as_of: string;
	version: string;
	engine: string;
	values: {
		date: string;
		value: number;
		lo80: number | null;
		hi80: number | null;
		lo95: number | null;
		hi95: number | null;
	}[];
	history: { period: string; value: number }[];
	coverage80: number | null;
	authorised_by: string | null;
	/** the approver's name (approved-forecast widgets of the registry, FCST-…) */
	approved_by?: string | null;
	in_production: boolean;
};
export type Kind = 'kpi' | 'line' | 'table' | 'sparkline' | 'bars' | 'change' | 'range' | 'next';
export type Published = {
	id: number;
	kind: Kind;
	title: string;
	horizon: number;
	data: WidgetData;
};

const num = (v: number | null | undefined) =>
	typeof v === 'number' ? fmt(v, Math.abs(v) >= 100 ? 'number' : 'number2') : '—';

function Spark({ d }: { d: WidgetData }) {
	const pts = [...d.history.map((h) => h.value), ...d.values.map((v) => v.value)];
	if (pts.length < 2) return null;
	const W = 240;
	const H = 48;
	const lo = Math.min(...pts);
	const hi = Math.max(...pts);
	const x = (i: number) => (i / (pts.length - 1)) * W;
	const y = (v: number) => 4 + (1 - (v - lo) / (hi - lo || 1)) * (H - 8);
	const split = d.history.length - 1;
	const path = (a: number, b: number) =>
		pts
			.slice(a, b + 1)
			.map((v, i) => `${i ? 'L' : 'M'}${x(a + i).toFixed(1)},${y(v).toFixed(1)}`)
			.join(' ');
	return (
		<svg
			viewBox={`0 0 ${W} ${H}`}
			width="100%"
			height={H}
			role="img"
			aria-label="Trend: history and forecast"
		>
			<path d={path(0, split)} fill="none" stroke="var(--ff-ink-series)" strokeWidth={1.6} />
			<path
				d={path(split, pts.length - 1)}
				fill="none"
				stroke="var(--ff-accent)"
				strokeWidth={2}
				strokeDasharray="4 3"
			/>
		</svg>
	);
}

export function ForecastWidget({ kind, title, d }: { kind: Kind; title: string; d: WidgetData }) {
	const last = d.values[d.values.length - 1];
	const lastActual = d.history[d.history.length - 1];
	const u = d.unit ? ` ${d.unit}` : '';
	const change = last && lastActual ? last.value / lastActual.value - 1 : null;
	return (
		<article className={styles.widget} aria-label={`Forecast widget: ${title}`}>
			<div className={styles.widgetHead}>
				<h3 className={styles.widgetTitle}>{title}</h3>
				<span className={styles.badge}>forecast</span>
			</div>
			{kind === 'kpi' && last && (
				<>
					<span className={styles.muted}>Expected, {monthYear(last.date)}</span>
					<span className={styles.widgetBig}>
						{num(last.value)}
						<span style={{ fontSize: '0.8rem', fontWeight: 400 }}>{u}</span>
					</span>
					<span className={styles.muted}>
						80% interval {num(last.lo80)} – {num(last.hi80)}
						{change !== null
							? ` · ${change >= 0 ? '+' : ''}${(change * 100).toFixed(1)}% vs ${monthYear(lastActual.period)} actual`
							: ''}
					</span>
				</>
			)}
			{kind === 'sparkline' && last && (
				<>
					<span className={styles.widgetBig} style={{ fontSize: '1.2rem' }}>
						{num(last.value)}
						<span style={{ fontSize: '0.75rem', fontWeight: 400 }}>
							{u} by {monthYear(last.date)}
						</span>
					</span>
					<Spark d={d} />
				</>
			)}
			{kind === 'line' && (
				<ForecastChart
					history={d.history}
					values={d.values.map((v) => ({
						target_date: v.date,
						predicted_value: v.value,
						lower_80: v.lo80,
						upper_80: v.hi80,
						lower_95: v.lo95,
						upper_95: v.hi95,
					}))}
					f="number"
					showMonths={12}
				/>
			)}
			{kind === 'table' && (
				<div className={shared.tableWrap}>
					<table className={shared.table}>
						<thead>
							<tr>
								<th>Month</th>
								<th className={shared.num}>Expected</th>
								<th className={shared.num}>80% interval</th>
							</tr>
						</thead>
						<tbody>
							{d.values.map((v) => (
								<tr key={v.date}>
									<td>{monthYear(v.date)}</td>
									<td className={shared.num}>{num(v.value)}</td>
									<td className={shared.num}>
										{v.lo80 === null ? '—' : `${num(v.lo80)} – ${num(v.hi80)}`}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
			{kind === 'bars' && <MonthBars d={d} />}
			{kind === 'change' && last && lastActual && (
				<>
					<span className={styles.muted}>
						{monthYear(last.date)} against {monthYear(lastActual.period)} actual
					</span>
					<span
						className={styles.widgetBig}
						style={{
							color:
								change !== null && change < 0
									? 'var(--ff-warn-text)'
									: 'var(--ff-accent-text)',
						}}
					>
						{change !== null
							? `${change >= 0 ? '+' : '−'}${Math.abs(change * 100).toFixed(1)}%`
							: '—'}
					</span>
					<span className={styles.muted}>
						{num(lastActual.value)} → {num(last.value)}
						{u}
					</span>
				</>
			)}
			{kind === 'range' && <RangeStrips d={d} />}
			{kind === 'next' && (
				<div className={styles.nextGrid}>
					{d.values.slice(0, 3).map((v) => (
						<div key={v.date} className={styles.nextCell}>
							<span className={styles.muted}>{monthYear(v.date)}</span>
							<b>{num(v.value)}</b>
							<span className={styles.hint}>
								{v.lo80 !== null ? `${num(v.lo80)} – ${num(v.hi80)}` : '\u00a0'}
							</span>
						</div>
					))}
				</div>
			)}
			<span className={styles.widgetFoot}>
				{d.name} {d.version} · {d.engine} · data to {monthYear(d.as_of)}
				{d.coverage80 !== null
					? ` · interval held in ${Math.round(d.coverage80 * 100)}% of backtests`
					: ''}
				{d.approved_by
					? ` · approved by ${d.approved_by}`
					: d.authorised_by
						? ` · authorised`
						: ''}
			</span>
		</article>
	);
}

/** One line per widget, for tight places (the chat home): the figure, its interval and a link to the forecast. */
function CompactForecasts({ ws }: { ws: Published[] }) {
	return (
		<div className={styles.chips}>
			{ws.map((w) => {
				const last = w.data.values[w.data.values.length - 1];
				if (!last) return null;
				return (
					<a
						key={w.id}
						href={`/forecasts?spec=${w.data.spec_id}`}
						className={styles.chip}
						aria-label={`Forecast widget: ${w.title}`}
					>
						<span className={styles.badge}>forecast</span>
						<span className={styles.chipTitle}>{w.title}</span>
						<b>
							{num(last.value)}
							{w.data.unit ? ` ${w.data.unit}` : ''}
						</b>
						<span className={styles.muted}>
							{monthYear(last.date)}
							{last.lo80 !== null
								? ` · 80%: ${num(last.lo80)} – ${num(last.hi80)}`
								: ''}
						</span>
					</a>
				);
			})}
		</div>
	);
}

export function PublishedForecasts({
	placement,
	heading = 'Forecasts',
	compact = false,
}: {
	placement: 'home' | 'dashboards' | 'forecasts';
	heading?: string;
	compact?: boolean;
}) {
	const [ws, setWs] = useState<Published[]>([]);
	useEffect(() => {
		let live = true;
		api<Published[]>(`/api/predict/insights/widgets?placement=${placement}`)
			.then((x) => live && setWs(x))
			.catch(() => undefined);
		return () => {
			live = false;
		};
	}, [placement]);
	if (!ws.length) return null;
	if (compact) return <CompactForecasts ws={ws} />;
	return (
		<section
			aria-label={`Published forecasts (${placement})`}
			style={{ display: 'flex', flexDirection: 'column', gap: 8 }}
		>
			<h2 className={shared.cardTitle} style={{ fontSize: '0.95rem' }}>
				{heading}
			</h2>
			<div className={styles.widgetGrid}>
				{ws.map((w) => (
					<ForecastWidget key={w.id} kind={w.kind} title={w.title} d={w.data} />
				))}
			</div>
		</section>
	);
}

/** A dashboard's Forecast row (Predictive Admin V3, slice 5): the forecasts an administrator placed on this dashboard,
 *  for this viewer (the API checks the dashboard and the audience), each from its authorised version's official run.
 *  Nothing is rendered when none is placed. */
export function DashboardForecastRow({
	dashId,
	gridClass,
}: {
	dashId: string;
	gridClass?: string;
}) {
	const [ws, setWs] = useState<Published[]>([]);
	useEffect(() => {
		let live = true;
		api<Published[]>(
			`/api/predict/insights/widgets?placement=${encodeURIComponent(`dashboard:${dashId}/forecast-row`)}`,
		)
			.then((x) => live && setWs(x))
			.catch(() => live && setWs([]));
		return () => {
			live = false;
		};
	}, [dashId]);
	if (!ws.length) return null;
	return (
		<section
			aria-label="Forecast row"
			style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 16 }}
		>
			<h2 className={shared.cardTitle} style={{ fontSize: '0.95rem', margin: 0 }}>
				Forecasts
			</h2>
			<div className={gridClass ?? styles.widgetGrid}>
				{ws.map((w) => (
					<ForecastWidget key={w.id} kind={w.kind} title={w.title} d={w.data} />
				))}
			</div>
		</section>
	);
}

/** Monthly bars of the expected value with the 80% interval as whiskers; the last actual as a dark bar first. */
function MonthBars({ d }: { d: WidgetData }) {
	const last = d.history[d.history.length - 1];
	const rows = [
		...(last
			? [{ label: monthYear(last.period), v: last.value, lo: null, hi: null, actual: true }]
			: []),
		...d.values.map((v) => ({
			label: monthYear(v.date),
			v: v.value,
			lo: v.lo80,
			hi: v.hi80,
			actual: false,
		})),
	];
	const all = rows.flatMap((r) => [r.v, r.lo ?? r.v, r.hi ?? r.v]);
	const lo0 = Math.min(...all);
	const hi0 = Math.max(...all);
	const pad = (hi0 - lo0) * 0.15 || Math.abs(hi0) * 0.05 || 1;
	const base = lo0 - pad;
	const top = hi0 + pad;
	const W = 300;
	const H = 120;
	const bw = W / Math.max(1, rows.length);
	const y = (v: number) => 6 + (1 - (v - base) / (top - base)) * (H - 26);
	return (
		<svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Monthly forecast bars">
			{rows.map((r, i) => (
				<g key={r.label}>
					<rect
						x={i * bw + bw * 0.2}
						y={y(r.v)}
						width={bw * 0.6}
						height={Math.max(1, H - 20 - y(r.v))}
						rx={3}
						fill={r.actual ? 'var(--ff-ink-series)' : '#b9a3f0'}
					/>
					{r.lo !== null && r.hi !== null && (
						<line
							x1={i * bw + bw / 2}
							x2={i * bw + bw / 2}
							y1={y(r.hi)}
							y2={y(r.lo)}
							stroke="var(--ff-accent)"
							strokeWidth={1.5}
						/>
					)}
					<text
						x={i * bw + bw / 2}
						y={H - 6}
						fontSize="9"
						textAnchor="middle"
						fill="var(--ff-chart-label)"
					>
						{r.label}
					</text>
				</g>
			))}
		</svg>
	);
}

/** For each month the 80% range as a strip on a shared axis, with the expected value as a dot. */
function RangeStrips({ d }: { d: WidgetData }) {
	const vals = d.values.filter((v) => v.lo80 !== null && v.hi80 !== null);
	if (!vals.length) return <span className={styles.muted}>No interval for this model.</span>;
	const lo = Math.min(...vals.map((v) => v.lo80 as number));
	const hi = Math.max(...vals.map((v) => v.hi80 as number));
	const x = (v: number) => ((v - lo) / (hi - lo || 1)) * 100;
	return (
		<div className={styles.ranges} role="img" aria-label="Expected range per month">
			{vals.map((v) => (
				<div key={v.date} className={styles.rangeRow}>
					<span className={styles.muted}>{monthYear(v.date)}</span>
					<span className={styles.rangeTrack}>
						<i
							style={{
								left: `${x(v.lo80 as number)}%`,
								width: `${Math.max(1, x(v.hi80 as number) - x(v.lo80 as number))}%`,
							}}
						/>
						<b style={{ left: `${x(v.value)}%` }} />
					</span>
					<span className={styles.hint}>{num(v.value)}</span>
				</div>
			))}
		</div>
	);
}
