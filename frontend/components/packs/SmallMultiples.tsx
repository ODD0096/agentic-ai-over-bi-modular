'use client';

/* SmallMultiples (design system, batch 2; owner, 19 and 22 Nov 2026): many measures against plan in one card with a
   switch Grid · Table · One. Grid: an open grid with hairline dividers, no boxes; per measure its name, a chip with
   the gap to plan, the latest value in dots and a mini line with the plan dashed. Table: a row per measure with its
   sparkline, latest, plan and the chip. One: the measures as a quiet text row and one large chart. Lines and chips
   are coloured by meaning: green when better than plan, red when worse, ink within 1% (`better` per measure). After
   the last closed month each measure shows its forecast, dashed, from the forecast engine's published run (owner,
   26 Nov 2026: "ik wil voor alles forecasts"); a measure whose model awaits approval says so instead. Rows: measure,
   unit, fmt, better, o, x, actual, plan, forecast, forecast_state. */

import { useState } from 'react';
import { DotOrText } from '@components/home/DotNumber';
import { fmt, LineChart, type Fmt, type Row } from './charts';
import styles from './packs.module.css';

const num = (v: unknown) => (v === null || v === undefined || v === '' ? null : Number(v));

type M = {
	name: string;
	unit: string;
	f: Fmt;
	better: string;
	pts: { x: string; a: number | null; p: number | null; fc: number | null }[];
	state: string;
	last: { x: string; a: number; p: number | null } | null;
	gap: number | null;
	tone: string;
};

function measures(rows: Row[]): M[] {
	const by = new Map<string, Row[]>();
	for (const r of [...rows].sort((p, q) => (num(p.o) ?? 0) - (num(q.o) ?? 0))) {
		const k = String(r.measure);
		by.set(k, [...(by.get(k) ?? []), r]);
	}
	return [...by.entries()].map(([name, rs]) => {
		const pts = rs
			.map((r) => ({ x: String(r.x), a: num(r.actual), p: num(r.plan), fc: num(r.forecast) }))
			.sort((p, q) => p.x.localeCompare(q.x));
		const la = [...pts].reverse().find((p) => p.a !== null);
		const last = la ? { x: la.x, a: la.a as number, p: la.p } : null;
		const better = String(rs[0]?.better ?? 'up');
		const gap = last && last.p ? (last.a - last.p) / Math.abs(last.p) : null;
		const good = gap === null ? null : better === 'down' ? gap <= 0 : gap >= 0;
		const tone =
			gap === null || Math.abs(gap) < 0.01
				? 'var(--ff-title)'
				: good
					? 'var(--ff-ok-text)'
					: 'var(--ff-bad-text)';
		return {
			name,
			unit: String(rs[0]?.unit ?? ''),
			f: (rs[0]?.fmt as Fmt) ?? 'number',
			better,
			state: String(rs[0]?.forecast_state ?? 'none'),
			pts,
			last,
			gap,
			tone,
		};
	});
}

function Chip({ m }: { m: M }) {
	if (m.gap === null) return <small className={styles.smChip}>no plan set</small>;
	return (
		<small className={styles.smChip} style={{ color: m.tone }}>
			{m.gap > 0 ? '+' : m.gap < 0 ? '−' : ''}
			{Math.abs(m.gap * 100).toFixed(1)}% vs plan
		</small>
	);
}

/** A line of the actual (coloured by meaning) and the plan dashed in yellow, the last month ringed. */
function Mini({
	m,
	w = 160,
	h = 44,
	axis = false,
}: {
	m: M;
	w?: number;
	h?: number;
	axis?: boolean;
}) {
	const vals = m.pts.flatMap((p) => [p.a, p.p, p.fc]).filter((v): v is number => v !== null);
	if (!vals.length) return null;
	const lo = Math.min(...vals);
	const hi = Math.max(...vals);
	const pad = (hi - lo) * 0.15 || Math.abs(hi) * 0.05 || 1;
	const n = Math.max(1, m.pts.length - 1);
	const m0 = axis ? 18 : 4;
	const X = (i: number) => m0 + (i / n) * (w - 2 * m0);
	const Y = (v: number) =>
		4 + (1 - (v - (lo - pad)) / (hi - lo + 2 * pad)) * (h - 8 - (axis ? 14 : 0));
	const path = (k: 'a' | 'p' | 'fc') =>
		m.pts
			.map((p, i) => (p[k] === null ? null : `${X(i)},${Y(p[k] as number)}`))
			.filter(Boolean)
			.join(' ');
	const li = m.pts.findIndex((p) => p.x === m.last?.x);
	return (
		<svg
			viewBox={`0 0 ${w} ${h}`}
			className={styles.smSvg}
			role="img"
			aria-label={`${m.name} by month`}
		>
			<polyline
				points={path('p')}
				fill="none"
				stroke="var(--ff-series-2)"
				strokeWidth={1.5}
				strokeDasharray="4 3"
			/>
			<polyline points={path('a')} fill="none" stroke={m.tone} strokeWidth={2} />
			<polyline
				points={path('fc')}
				fill="none"
				stroke="var(--ff-series-3)"
				strokeWidth={1.75}
				strokeDasharray="2 3"
			/>
			{m.last && li >= 0 && (
				<circle
					cx={X(li)}
					cy={Y(m.last.a)}
					r={3.5}
					fill="var(--ff-surface-solid, #fff)"
					stroke={m.tone}
					strokeWidth={2}
				/>
			)}
			{axis &&
				m.pts.map((p, i) =>
					i % 2 === 0 ? (
						<text
							key={p.x}
							x={X(i)}
							y={h - 2}
							fontSize="10"
							textAnchor="middle"
							fill="var(--ff-chart-label)"
						>
							{new Date(p.x).toLocaleString('en-GB', { month: 'short' })}
						</text>
					) : null,
				)}
		</svg>
	);
}

export function SmallMultiples({ rows, focus }: { rows: Row[]; focus?: string }) {
	const ms = measures(rows);
	const [view, setView] = useState<'Grid' | 'Table' | 'One'>(focus ? 'One' : 'Grid');
	const [one, setOne] = useState(
		focus && ms.some((m) => m.name === focus) ? focus : (ms[0]?.name ?? ''),
	);
	if (!ms.length) return <p className={styles.empty}>No operational series for this period.</p>;
	const cur = ms.find((m) => m.name === one) ?? ms[0]!;
	return (
		<div className={styles.smWrap}>
			<div className={styles.ctRow} role="tablist">
				{(['Grid', 'Table', 'One'] as const).map((v) => (
					<button
						key={v}
						type="button"
						role="tab"
						aria-selected={v === view}
						className={v === view ? styles.ctOn : styles.ct}
						onClick={() => setView(v)}
					>
						{v}
					</button>
				))}
			</div>
			{view === 'Grid' && (
				<div className={styles.smGrid}>
					{ms.map((m) => (
						<button
							key={m.name}
							type="button"
							className={styles.smCell}
							onClick={() => {
								setOne(m.name);
								setView('One');
							}}
						>
							<span className={styles.smName}>
								{m.name} <small>({m.unit})</small>
							</span>
							<Chip m={m} />
							<span className={styles.smVal}>
								{m.last ? <DotOrText value={fmt(m.last.a, m.f)} size={18} /> : '—'}
							</span>
							<Mini m={m} />
							{m.state === 'awaiting approval' && (
								<small className={styles.smNote}>
									forecast awaits model approval
								</small>
							)}
						</button>
					))}
				</div>
			)}
			{view === 'Table' && (
				<table className={styles.smTable}>
					<thead>
						<tr>
							<th>Measure</th>
							<th>12 months</th>
							<th>Latest</th>
							<th>Plan</th>
							<th>Gap</th>
						</tr>
					</thead>
					<tbody>
						{ms.map((m) => (
							<tr key={m.name}>
								<th scope="row">
									{m.name} <small>({m.unit})</small>
								</th>
								<td>
									<Mini m={m} w={120} h={28} />
								</td>
								<td>{m.last ? fmt(m.last.a, m.f) : '—'}</td>
								<td>{m.last?.p != null ? fmt(m.last.p, m.f) : '—'}</td>
								<td>
									<Chip m={m} />
								</td>
							</tr>
						))}
					</tbody>
				</table>
			)}
			{view === 'One' && (
				<div className={styles.smOne}>
					<div className={styles.psFacets} role="tablist">
						{ms.map((m) => (
							<button
								key={m.name}
								type="button"
								role="tab"
								aria-selected={m.name === cur.name}
								className={m.name === cur.name ? styles.psOn : styles.ps}
								onClick={() => setOne(m.name)}
							>
								{m.name}
							</button>
						))}
					</div>
					<div className={styles.smOneHead}>
						<span className={styles.smVal}>
							{cur.last ? (
								<DotOrText value={fmt(cur.last.a, cur.f)} size={26} />
							) : (
								'—'
							)}
						</span>
						<small>
							{cur.unit}
							{cur.last?.p != null ? ` · plan ${fmt(cur.last.p, cur.f)}` : ''}
						</small>
						<Chip m={cur} />
					</div>
					{cur.state === 'awaiting approval' && (
						<p className={styles.smNote}>
							The forecast of {cur.name} appears here once its model is approved and
							published in Admin → Predictive.
						</p>
					)}
					{/* the One view draws with the dashboards' own line chart (owner, 22 Nov 2026: "like the previous one
					    more"): legend, axis, hover, the plan dashed */}
					<div className={styles.smOneChart}>
						<LineChart
							rows={cur.pts.flatMap((p) => [
								...(p.a !== null ? [{ x: p.x, series: 'Actual', value: p.a }] : []),
								...(p.p !== null ? [{ x: p.x, series: 'Plan', value: p.p }] : []),
								...(p.fc !== null
									? [{ x: p.x, series: 'Forecast', value: p.fc }]
									: []),
							])}
							f={cur.f}
							order={['Actual', 'Plan', 'Forecast']}
							dashed={['Plan', 'Forecast']}
							better={cur.better}
						/>
					</div>
				</div>
			)}
		</div>
	);
}
