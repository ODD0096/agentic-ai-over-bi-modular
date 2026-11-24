'use client';

/* Driver analysis per month: for every month the model has seen and every forecast month, how much each input pushed the
   value up or down from its starting point, as diverging stacked bars (one colour per input). Hover a month for the
   numbers; click a forecast month to open its waterfall above. Every bar is a stored SHAP value (or STL component) of
   that month: the bars of a month add up to its value minus the starting point. */

import { useEffect, useState } from 'react';
import { fmt, monthYear } from '@/components/packs/charts';
import { api } from '@/lib/predict/api';
import styles from './insights.module.css';
import { plainError } from '@/lib/failText';

type Point = {
	period: string;
	kind: 'history' | 'forecast';
	step?: number;
	actual: number | null;
	start: number;
	value: number;
	contributions: Record<string, number>;
};
type Timeline = {
	engine_name: string;
	unit: string | null;
	method: string;
	start_label: string;
	features: string[];
	points: Point[];
	note: string;
};

const COLORS = [
	'var(--ff-accent)',
	'#e0761f',
	'#0b6bcb',
	'#168a4c',
	'#b42318',
	'#8a6d00',
	'#7a5af8',
	'var(--ff-ink-series)',
];
const n0 = (v: number) => fmt(v, Math.abs(v) >= 100 ? 'number' : 'number2');

export function DriverTimeline({
	modelVersionId,
	runId,
	selectedStep,
	onPickStep,
}: {
	modelVersionId: number;
	runId?: number;
	selectedStep?: number;
	onPickStep?: (k: number) => void;
}) {
	const [d, setD] = useState<Timeline | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [tip, setTip] = useState<number | null>(null);
	const [hidden, setHidden] = useState<string[]>([]);
	useEffect(() => {
		let live = true;
		api<Timeline>(
			`/api/predict/insights/models/${modelVersionId}/drivers/timeline${runId ? `?run_id=${runId}` : ''}`,
		)
			.then((x) => live && setD(x))
			.catch((e: Error) => live && setErr(plainError(e)));
		return () => {
			live = false;
		};
	}, [modelVersionId, runId]);
	if (err) return <p className={styles.muted}>The timeline is not available: {err}</p>;
	if (!d) return <p className={styles.muted}>Calculating the drivers per month…</p>;

	const feats = d.features.filter((f) => !hidden.includes(f));
	const color = (f: string) => COLORS[d.features.indexOf(f) % COLORS.length];
	const sums = d.points.map((p) => {
		let pos = 0;
		let neg = 0;
		for (const f of feats) {
			const v = p.contributions[f] ?? 0;
			if (v >= 0) pos += v;
			else neg += v;
		}
		return { pos, neg };
	});
	const max = Math.max(1e-9, ...sums.map((s) => Math.max(s.pos, -s.neg)));
	const W = 760;
	const H = 220;
	const P = { l: 48, r: 8, t: 10, b: 26 };
	const bw = (W - P.l - P.r) / d.points.length;
	const y0 = P.t + (H - P.t - P.b) / 2;
	const sc = (v: number) => (v / max) * ((H - P.t - P.b) / 2);
	const firstFc = d.points.findIndex((p) => p.kind === 'forecast');
	const t = tip !== null ? d.points[tip] : null;
	return (
		<div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
			<div className={styles.spread}>
				<b style={{ fontSize: '0.86rem' }}>Drivers per month</b>
				<span className={styles.hint}>
					{d.engine_name} · in {d.unit ?? 'the forecast unit'} · click a forecast month
					for its waterfall
				</span>
			</div>
			<div style={{ position: 'relative' }}>
				<svg
					viewBox={`0 0 ${W} ${H}`}
					width="100%"
					role="img"
					aria-label="Drivers per month"
					onMouseLeave={() => setTip(null)}
				>
					<line x1={P.l} x2={W - P.r} y1={y0} y2={y0} stroke="var(--ff-chart-axis)" />
					<text x={P.l - 6} y={P.t + 8} fontSize="10" textAnchor="end" fill="var(--ff-chart-label)">
						+{n0(max)}
					</text>
					<text x={P.l - 6} y={H - P.b} fontSize="10" textAnchor="end" fill="var(--ff-chart-label)">
						−{n0(max)}
					</text>
					{firstFc > 0 && (
						<>
							<rect
								x={P.l + firstFc * bw}
								y={P.t}
								width={(d.points.length - firstFc) * bw}
								height={H - P.t - P.b}
								fill="var(--ff-accent)"
								opacity={0.05}
							/>
							<text
								x={P.l + firstFc * bw + 4}
								y={P.t + 10}
								fontSize="10"
								fill="var(--ff-accent)"
							>
								forecast
							</text>
						</>
					)}
					{d.points.map((p, i) => {
						let up = y0;
						let down = y0;
						const x = P.l + i * bw + bw * 0.15;
						const w = bw * 0.7;
						const isSel = p.kind === 'forecast' && p.step === selectedStep;
						return (
							<g
								key={p.period}
								onMouseEnter={() => setTip(i)}
								onClick={() =>
									p.kind === 'forecast' && p.step && onPickStep?.(p.step)
								}
								style={{
									cursor:
										p.kind === 'forecast' && onPickStep ? 'pointer' : 'default',
								}}
							>
								<rect
									x={P.l + i * bw}
									y={P.t}
									width={bw}
									height={H - P.t - P.b}
									fill="transparent"
								/>
								{feats.map((f) => {
									const v = p.contributions[f] ?? 0;
									const hgt = Math.abs(sc(v));
									if (!hgt) return null;
									const yy = v >= 0 ? (up -= hgt) : down;
									if (v < 0) down += hgt;
									return (
										<rect
											key={f}
											x={x}
											y={yy}
											width={w}
											height={Math.max(0.5, hgt)}
											fill={color(f)}
											opacity={p.kind === 'forecast' ? 1 : 0.75}
										/>
									);
								})}
								{isSel && (
									<rect
										x={P.l + i * bw + 1}
										y={P.t}
										width={bw - 2}
										height={H - P.t - P.b}
										fill="none"
										stroke="var(--ff-ink-series)"
										strokeDasharray="3 2"
									/>
								)}
								{(i === 0 ||
									i === firstFc ||
									i === d.points.length - 1 ||
									i % 6 === 0) && (
									<text
										x={P.l + i * bw + bw / 2}
										y={H - 8}
										fontSize="9.5"
										textAnchor="middle"
										fill="var(--ff-chart-label)"
									>
										{monthYear(p.period)}
									</text>
								)}
							</g>
						);
					})}
				</svg>
				{t && (
					<div
						className={styles.timelineTip}
						style={{ left: `${Math.min(70, ((P.l + (tip ?? 0) * bw) / W) * 100)}%` }}
						role="status"
					>
						<b>
							{monthYear(t.period)}{' '}
							{t.kind === 'forecast' ? `(forecast, +${t.step})` : ''}
						</b>
						<span>
							{d.start_label}: {n0(t.start)}
						</span>
						{d.features
							.filter((f) => Math.abs(t.contributions[f] ?? 0) > 0)
							.map((f) => (
								<span key={f}>
									<i className={styles.sw} style={{ background: color(f) }} />
									{f}: {(t.contributions[f] ?? 0) >= 0 ? '+' : '−'}
									{n0(Math.abs(t.contributions[f] ?? 0))}
								</span>
							))}
						<span>
							<b>
								{t.kind === 'forecast' ? 'Forecast' : 'Model value'}: {n0(t.value)}
							</b>
							{t.actual !== null ? ` · actual ${n0(t.actual)}` : ''}
						</span>
					</div>
				)}
			</div>
			<div className={styles.legendRow} role="group" aria-label="Inputs">
				{d.features.map((f) => (
					<button
						key={f}
						type="button"
						className={styles.legendBtn}
						aria-pressed={!hidden.includes(f)}
						onClick={() =>
							setHidden((h) => (h.includes(f) ? h.filter((x) => x !== f) : [...h, f]))
						}
						style={{ opacity: hidden.includes(f) ? 0.4 : 1 }}
					>
						<i className={styles.sw} style={{ background: color(f) }} />
						{f}
					</button>
				))}
			</div>
			<p className={styles.hint} style={{ margin: 0 }}>
				{d.method}. {d.note} Click an input to hide or show it.
			</p>
		</div>
	);
}
