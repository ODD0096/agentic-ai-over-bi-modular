'use client';

/* Each driver against the forecast measure (X against Y): every month as a dot with a straight-line fit and the
   correlation, and next to it what the model learned from that driver: how much a change in the driver moved the
   forecast (SHAP). Association, not proof of cause; stated on the view. */

import { useEffect, useState } from 'react';
import { fmt, monthYear } from '@/components/packs/charts';
import { api } from '@/lib/predict/api';
import styles from './insights.module.css';
import { plainError } from '@/lib/failText';

type Driver = {
	name: string;
	correlation: number;
	slope: number;
	intercept: number;
	points: { period: string; x: number; y: number }[];
	dependence: { period: string; change: number; impact: number }[];
	projection: string;
	projected: number[];
	importance: number;
};
type XY = { unit: string | null; target: string; drivers: Driver[]; note: string };

const n0 = (v: number) => fmt(v, Math.abs(v) >= 100 ? 'number' : 'number2');

export function Scatter({
	points,
	xLabel,
	yLabel,
	line,
	label = 'X against Y',
	color = 'var(--ff-accent)',
}: {
	points: { x: number; y: number; title?: string }[];
	xLabel: string;
	yLabel: string;
	line?: { slope: number; intercept: number };
	label?: string;
	color?: string;
}) {
	const [tip, setTip] = useState<number | null>(null);
	if (!points.length) return null;
	const W = 340;
	const H = 230;
	const P = { l: 52, r: 10, t: 10, b: 36 };
	const xs = points.map((p) => p.x);
	const ys = points.map((p) => p.y);
	const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
	const [y0, y1] = [Math.min(...ys), Math.max(...ys)];
	const px = (x: number) => P.l + ((x - x0) / (x1 - x0 || 1)) * (W - P.l - P.r);
	const py = (y: number) => P.t + (1 - (y - y0) / (y1 - y0 || 1)) * (H - P.t - P.b);
	return (
		<div style={{ position: 'relative' }}>
			<svg
				viewBox={`0 0 ${W} ${H}`}
				width="100%"
				role="img"
				aria-label={label}
				onMouseLeave={() => setTip(null)}
			>
				<line x1={P.l} x2={W - P.r} y1={H - P.b} y2={H - P.b} stroke="var(--ff-chart-axis)" />
				<line x1={P.l} x2={P.l} y1={P.t} y2={H - P.b} stroke="var(--ff-chart-axis)" />
				{y0 < 0 && y1 > 0 && (
					<line
						x1={P.l}
						x2={W - P.r}
						y1={py(0)}
						y2={py(0)}
						stroke="var(--ff-chart-grid)"
						strokeDasharray="3 3"
					/>
				)}
				{line && (
					<line
						x1={px(x0)}
						y1={py(line.slope * x0 + line.intercept)}
						x2={px(x1)}
						y2={py(line.slope * x1 + line.intercept)}
						stroke="var(--ff-ink-series)"
						strokeWidth={1.5}
						strokeDasharray="5 4"
					/>
				)}
				{points.map((p, i) => (
					<circle
						key={i}
						cx={px(p.x)}
						cy={py(p.y)}
						r={tip === i ? 5 : 3.5}
						fill={color}
						opacity={0.75}
						onMouseEnter={() => setTip(i)}
					/>
				))}
				<text x={P.l - 6} y={P.t + 8} fontSize="9.5" textAnchor="end" fill="var(--ff-chart-label)">
					{n0(y1)}
				</text>
				<text x={P.l - 6} y={H - P.b} fontSize="9.5" textAnchor="end" fill="var(--ff-chart-label)">
					{n0(y0)}
				</text>
				<text x={P.l} y={H - P.b + 13} fontSize="9.5" fill="var(--ff-chart-label)">
					{n0(x0)}
				</text>
				<text x={W - P.r} y={H - P.b + 13} fontSize="9.5" textAnchor="end" fill="var(--ff-chart-label)">
					{n0(x1)}
				</text>
				<text
					x={(P.l + W - P.r) / 2}
					y={H - 4}
					fontSize="10"
					textAnchor="middle"
					fill="var(--ff-chart-label)"
				>
					{xLabel}
				</text>
				<text
					x={12}
					y={(P.t + H - P.b) / 2}
					fontSize="10"
					textAnchor="middle"
					fill="var(--ff-chart-label)"
					transform={`rotate(-90 12 ${(P.t + H - P.b) / 2})`}
				>
					{yLabel}
				</text>
			</svg>
			{tip !== null && (
				<div
					className={styles.timelineTip}
					style={{
						left: `${Math.min(55, (px(points[tip].x) / W) * 100)}%`,
						minWidth: 150,
					}}
					role="status"
				>
					{points[tip].title && <b>{points[tip].title}</b>}
					<span>
						{xLabel}: {n0(points[tip].x)}
					</span>
					<span>
						{yLabel}: {n0(points[tip].y)}
					</span>
				</div>
			)}
		</div>
	);
}

export function DriverXY({ modelVersionId }: { modelVersionId: number }) {
	const [d, setD] = useState<XY | null>(null);
	const [err, setErr] = useState<string | null>(null);
	useEffect(() => {
		let live = true;
		api<XY>(`/api/predict/insights/models/${modelVersionId}/drivers/xy`)
			.then((x) => live && setD(x))
			.catch((e: Error) => live && setErr(plainError(e)));
		return () => {
			live = false;
		};
	}, [modelVersionId]);
	if (err || !d || !d.drivers.length) return null;
	const total = d.drivers.reduce((a, b) => a + b.importance, 0) || 1;
	const u = d.unit ? ` (${d.unit})` : '';
	return (
		<section
			style={{ display: 'flex', flexDirection: 'column', gap: 10 }}
			aria-label="Drivers against the forecast"
		>
			<b style={{ fontSize: '0.9rem' }}>
				What drives it: each driver against {d.target.toLowerCase()}
			</b>
			{d.drivers.map((x) => (
				<div key={x.name} className={styles.xyCard}>
					<div className={styles.spread}>
						<span>
							<b>{x.name}</b>
							<span className={styles.muted}>
								{' '}
								· {Math.round((x.importance / total) * 100)}% of what the drivers
								explain · correlation {x.correlation.toFixed(2)}
							</span>
						</span>
						<span className={styles.hint}>future values: {x.projection}</span>
					</div>
					<div className={styles.xyGrid}>
						<div>
							<span className={styles.hint}>
								Every month: {x.name.toLowerCase()} (X) against the measure (Y)
							</span>
							<Scatter
								points={x.points.map((p) => ({
									x: p.x,
									y: p.y,
									title: monthYear(p.period),
								}))}
								xLabel={x.name}
								yLabel={`${d.target}${u}`}
								line={{ slope: x.slope, intercept: x.intercept }}
								label={`${x.name} against ${d.target}`}
							/>
						</div>
						<div>
							<span className={styles.hint}>
								What the model learned: change in {x.name.toLowerCase()} against its
								effect on the forecast
							</span>
							<Scatter
								points={x.dependence.map((p) => ({
									x: p.change,
									y: p.impact,
									title: monthYear(p.period),
								}))}
								xLabel={`Change in ${x.name.toLowerCase()}`}
								yLabel={`Effect${u}`}
								label={`What the model learned from ${x.name}`}
								color="#e0761f"
							/>
						</div>
					</div>
				</div>
			))}
			<p className={styles.hint} style={{ margin: 0 }}>
				{d.note}
			</p>
		</section>
	);
}
