'use client';

/* History (solid) and forecast (violet) with its 80% and 95% intervals as bands. Every point is a stored row:
   the history from the model's training dataset, the forecast from the forecast run. */

import { useState } from 'react';
import { fmt, fmtDate, type Fmt } from '@/components/packs/charts';
import styles from '@/components/packs/packs.module.css';

export type Point = { period: string; value: number };
export type FValue = {
	target_date: string;
	predicted_value: number;
	lower_80: number | null;
	upper_80: number | null;
	lower_95: number | null;
	upper_95: number | null;
};

const month = (iso: string, y = false) =>
	new Date(`${iso.slice(0, 7)}-01T00:00:00Z`).toLocaleDateString('en-GB', {
		month: 'short',
		...(y ? { year: '2-digit' } : {}),
		timeZone: 'UTC',
	});

export function ForecastChart({
	history,
	values,
	f,
	showMonths = 24,
}: {
	history: Point[];
	values: FValue[];
	f: Fmt;
	showMonths?: number;
}) {
	const [tip, setTip] = useState<{ x: number; y: number; i: number } | null>(null);
	const hist = history.slice(-showMonths);
	const xs = [
		...hist.map((h) => h.period.slice(0, 7)),
		...values.map((v) => v.target_date.slice(0, 7)),
	];
	if (!xs.length) return <p className={styles.empty}>No forecast yet.</p>;
	const all = [
		...hist.map((h) => h.value),
		...values.flatMap((v) => [
			v.predicted_value,
			v.lower_95 ?? v.predicted_value,
			v.upper_95 ?? v.predicted_value,
		]),
	];
	let lo = Math.min(...all);
	let hi = Math.max(...all);
	const pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.1 || 1;
	lo -= pad;
	hi += pad;
	const W = 760;
	const H = 280;
	const L = 58;
	const R = 14;
	const T = 12;
	const B = 28;
	const X = (i: number) => L + (i / Math.max(xs.length - 1, 1)) * (W - L - R);
	const Y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
	const off = hist.length;
	const band = (loK: 'lower_80' | 'lower_95', hiK: 'upper_80' | 'upper_95') => {
		// from the last actual, along the upper bounds, back along the lower bounds
		const anchor = hist.length ? [`${X(off - 1)},${Y(hist[hist.length - 1].value)}`] : [];
		const up = values.map((v, i) => `${X(off + i)},${Y(v[hiK] ?? v.predicted_value)}`);
		const dn = values
			.map((v, i) => `${X(off + i)},${Y(v[loK] ?? v.predicted_value)}`)
			.reverse();
		return `M${[...anchor, ...up, ...dn].join(' L')} Z`;
	};
	const histPath = hist.map((h, i) => `${i ? 'L' : 'M'}${X(i)},${Y(h.value)}`).join('');
	const fcPath =
		(hist.length ? `M${X(off - 1)},${Y(hist[hist.length - 1].value)}` : '') +
		values
			.map((v, i) => `${hist.length || i ? 'L' : 'M'}${X(off + i)},${Y(v.predicted_value)}`)
			.join('');
	const ticks = [0, 0.25, 0.5, 0.75, 1].map((k) => lo + k * (hi - lo));
	const every = Math.max(1, Math.ceil(xs.length / 9));
	const body = (i: number) => {
		if (i < off)
			return { title: month(xs[i], true), lines: [`Actual: ${fmt(hist[i].value, f)}`] };
		const v = values[i - off];
		return {
			title: `${fmtDate(v.target_date)} (forecast)`,
			lines: [
				`Expected: ${fmt(v.predicted_value, f)}`,
				v.lower_80 !== null
					? `80% interval: ${fmt(v.lower_80, f)} – ${fmt(v.upper_80, f)}`
					: '',
				v.lower_95 !== null
					? `95% interval: ${fmt(v.lower_95, f)} – ${fmt(v.upper_95, f)}`
					: '',
			].filter(Boolean),
		};
	};
	return (
		<div className={styles.chartWrap} onMouseLeave={() => setTip(null)}>
			<div className={styles.legend}>
				<span>
					<i style={{ background: 'var(--ff-ink-series)' }} />
					Actual
				</span>
				<span>
					<i style={{ background: 'var(--ff-accent)' }} />
					Forecast
				</span>
				<span>
					<i style={{ background: 'color-mix(in srgb, var(--ff-accent-hi) 30%, transparent)' }} />
					80% interval
				</span>
				<span>
					<i style={{ background: 'color-mix(in srgb, var(--ff-accent-hi) 16%, transparent)' }} />
					95% interval
				</span>
			</div>
			<svg
				viewBox={`0 0 ${W} ${H}`}
				className={styles.svg}
				role="img"
				aria-label="Forecast with intervals"
			>
				{ticks.map((t) => (
					<g key={t}>
						<line x1={L} x2={W - R} y1={Y(t)} y2={Y(t)} stroke="var(--ff-chart-grid)" />
						<text x={L - 6} y={Y(t) + 3} fontSize="10" textAnchor="end" fill="var(--ff-chart-label)">
							{fmt(t, f === 'money2' ? 'money' : f)}
						</text>
					</g>
				))}
				{values.length > 0 && (
					<>
						<path d={band('lower_95', 'upper_95')} fill="color-mix(in srgb, var(--ff-accent-hi) 16%, transparent)" />
						<path d={band('lower_80', 'upper_80')} fill="color-mix(in srgb, var(--ff-accent-hi) 30%, transparent)" />
						<line
							x1={X(off - 0.5)}
							x2={X(off - 0.5)}
							y1={T}
							y2={H - B}
							stroke="var(--ff-chart-axis)"
							strokeDasharray="3 3"
						/>
						<text x={X(off - 0.5) + 4} y={T + 10} fontSize="10" fill="var(--ff-chart-label)">
							forecast
						</text>
					</>
				)}
				<path
					d={histPath}
					fill="none"
					stroke="var(--ff-ink-series)"
					strokeWidth="2.2"
					strokeLinejoin="round"
				/>
				<path
					d={fcPath}
					fill="none"
					stroke="var(--ff-accent)"
					strokeWidth="2.4"
					strokeDasharray="6 4"
					strokeLinejoin="round"
				/>
				{values.map((v, i) => (
					<circle
						key={v.target_date}
						cx={X(off + i)}
						cy={Y(v.predicted_value)}
						r="3.2"
						fill="var(--ff-accent)"
					/>
				))}
				{xs.map((x, i) =>
					i % every === 0 || i === off ? (
						<text
							key={x + i}
							x={X(i)}
							y={H - 9}
							fontSize="10"
							textAnchor="middle"
							fill={i >= off ? 'var(--ff-accent-text)' : 'var(--ff-chart-label)'}
						>
							{month(x, i === 0 || x.endsWith('-01'))}
						</text>
					) : null,
				)}
				{xs.map((x, i) => (
					<rect
						key={`h${x}${i}`}
						x={X(i) - (W - L - R) / Math.max(xs.length - 1, 1) / 2}
						y={T}
						width={(W - L - R) / Math.max(xs.length - 1, 1)}
						height={H - T - B}
						fill="transparent"
						onMouseEnter={(e) => {
							const box = (
								e.currentTarget.ownerSVGElement as SVGSVGElement
							).getBoundingClientRect();
							const k = box.width / W;
							setTip({ x: X(i) * k, y: T * k + 30, i });
						}}
					/>
				))}
			</svg>
			{tip && (
				<div className={styles.tip} style={{ left: tip.x, top: tip.y }}>
					<b>{body(tip.i).title}</b>
					{body(tip.i).lines.map((l) => (
						<div key={l}>{l}</div>
					))}
				</div>
			)}
		</div>
	);
}
