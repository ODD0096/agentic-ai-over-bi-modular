'use client';

/* Predictive Admin V3, slice 4: the top of 03 Test & drivers — the recommended model (or the best candidate when none
   meets every criterion) against the best baseline, its error per backtest origin, the untouched holdout as forecast
   against what happened, and four tiles. Every figure is a stored metric of the version (API); nothing is computed
   beyond picking the version and the baseline to compare with. */

import { useEffect, useState } from 'react';
import { api } from '@/lib/predict/api';
import styles from './testOverview.module.css';

export type OverviewModel = {
	id: number;
	version_label: string;
	engine: string;
	is_baseline?: boolean;
	metrics: {
		rolling: Record<string, number | null>;
		holdout: Record<string, number | null>;
	};
	acceptance: {
		all_pass: boolean;
		criteria?: { criterion: string; required: number | null; pass: boolean }[];
	} | null;
	per_origin?: { origin: string; wape: number | null }[];
	history?: { months: number; first: string; last: string } | null;
};

type Row = {
	target: string;
	actual: number;
	forecast: number;
	lo80: number | null;
	hi80: number | null;
};

const pct = (v: number | null | undefined, d = 1) =>
	v === null || v === undefined ? '—' : `${(v * 100).toFixed(d)}%`;
const mon = (iso: string, y = false) =>
	new Date(`${iso.slice(0, 7)}-01T00:00:00Z`).toLocaleDateString('en-GB', {
		month: 'short',
		...(y ? { year: 'numeric' } : {}),
		timeZone: 'UTC',
	});
const compact = (v: number) =>
	Math.abs(v) >= 1e6
		? `${(v / 1e6).toFixed(1)}M`
		: Math.abs(v) >= 1e3
			? `${(v / 1e3).toFixed(1)}k`
			: v.toFixed(Math.abs(v) < 10 ? 1 : 0);

function Spark({ values }: { values: number[] }) {
	if (values.length < 2) return null;
	const w = 220,
		h = 54,
		lo = Math.min(...values),
		hi = Math.max(...values),
		span = hi - lo || 1;
	const pts = values.map(
		(v, i) =>
			[
				(i / (values.length - 1)) * (w - 8) + 4,
				h - 6 - ((v - lo) / span) * (h - 12),
			] as const,
	);
	const d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
	const last = pts[pts.length - 1];
	return (
		<svg
			viewBox={`0 0 ${w} ${h}`}
			className={styles.spark}
			role="img"
			aria-label="WAPE per backtest origin"
		>
			<path d={`${d} L${last[0]},${h} L${pts[0][0]},${h} Z`} className={styles.sparkArea} />
			<path d={d} className={styles.sparkLine} />
			<circle cx={last[0]} cy={last[1]} r={3.5} className={styles.sparkDot} />
		</svg>
	);
}

function Holdout({ rows }: { rows: Row[] }) {
	const [tip, setTip] = useState<number | null>(null);
	if (!rows.length)
		return <p className={styles.muted}>No holdout months are stored for this version.</p>;
	const w = 560,
		h = 200,
		padL = 44,
		padB = 26,
		padT = 10;
	const vals = rows.flatMap((r) => [
		r.actual,
		r.forecast,
		r.lo80 ?? r.forecast,
		r.hi80 ?? r.forecast,
	]);
	const lo = Math.min(...vals),
		hi = Math.max(...vals),
		span = hi - lo || 1;
	const x = (i: number) =>
		padL + (rows.length === 1 ? 0.5 : i / (rows.length - 1)) * (w - padL - 12);
	const y = (v: number) => padT + (1 - (v - lo) / span) * (h - padT - padB);
	const line = (k: 'actual' | 'forecast') =>
		rows.map((r, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(r[k]).toFixed(1)}`).join(' ');
	const band = rows.every((r) => r.lo80 !== null && r.hi80 !== null)
		? rows.map((r, i) => `${i ? 'L' : 'M'}${x(i)},${y(r.hi80!)}`).join(' ') +
			' ' +
			[...rows]
				.reverse()
				.map((r, j) => `L${x(rows.length - 1 - j)},${y(r.lo80!)}`)
				.join(' ') +
			' Z'
		: null;
	const ticks = [lo, lo + span / 2, hi];
	return (
		<div className={styles.chartWrap}>
			<svg
				viewBox={`0 0 ${w} ${h}`}
				className={styles.chart}
				role="img"
				aria-label="Holdout: forecast against what happened"
				onMouseLeave={() => setTip(null)}
			>
				{ticks.map((t) => (
					<g key={t}>
						<line x1={padL} x2={w - 8} y1={y(t)} y2={y(t)} className={styles.grid} />
						<text x={padL - 6} y={y(t) + 4} textAnchor="end" className={styles.axis}>
							{compact(t)}
						</text>
					</g>
				))}
				{band && <path d={band} className={styles.band} />}
				<path d={line('actual')} className={styles.actual} />
				<path d={line('forecast')} className={styles.forecast} />
				{rows.map((r, i) => (
					<g key={r.target}>
						<circle cx={x(i)} cy={y(r.actual)} r={3} className={styles.actualDot} />
						<circle cx={x(i)} cy={y(r.forecast)} r={3} className={styles.forecastDot} />
						<text x={x(i)} y={h - 8} textAnchor="middle" className={styles.axis}>
							{mon(r.target)}
						</text>
						<rect
							x={x(i) - 14}
							y={0}
							width={28}
							height={h - padB}
							fill="transparent"
							onMouseEnter={() => setTip(i)}
						/>
					</g>
				))}
			</svg>
			{tip !== null && (
				<div className={styles.tip} role="status">
					<strong>{mon(rows[tip].target, true)}</strong> · actual{' '}
					{compact(rows[tip].actual)} · forecast {compact(rows[tip].forecast)}
					{rows[tip].lo80 !== null && rows[tip].hi80 !== null
						? ` · 80% ${compact(rows[tip].lo80!)}–${compact(rows[tip].hi80!)}`
						: ''}
				</div>
			)}
			<div className={styles.legend}>
				<span className={styles.lgActual}>Actual</span>
				<span className={styles.lgForecast}>Forecast</span>
				{band && <span className={styles.lgBand}>80% interval</span>}
			</div>
		</div>
	);
}

export function TestOverview({
	models,
	engineName,
}: {
	models: OverviewModel[];
	engineName: (engine: string) => string;
}) {
	const cands = models.filter((m) => !m.is_baseline);
	const bases = models.filter((m) => m.is_baseline);
	const rec = cands.find((m) => m.acceptance?.all_pass);
	const pick =
		rec ??
		[...cands].sort(
			(a, b) => (a.metrics.rolling.wape ?? Infinity) - (b.metrics.rolling.wape ?? Infinity),
		)[0];
	const base = [...bases].sort(
		(a, b) => (a.metrics.rolling.wape ?? Infinity) - (b.metrics.rolling.wape ?? Infinity),
	)[0];
	const [rows, setRows] = useState<Row[] | null>(null);
	useEffect(() => {
		if (!pick) return;
		let live = true;
		api<{ holdout: Row[] }>(`/api/predict/models/${pick.id}/backtest`)
			.then((d) => live && setRows(d.holdout))
			.catch(() => live && setRows([]));
		return () => {
			live = false;
		};
	}, [pick?.id]); // eslint-disable-line react-hooks/exhaustive-deps -- the version is the only input
	if (!pick) return null;
	const roll = pick.metrics.rolling,
		hold = pick.metrics.holdout;
	const biasLimit = pick.acceptance?.criteria?.find((c) =>
		c.criterion.startsWith('Absolute bias'),
	)?.required;
	const covGap = pick.acceptance?.criteria?.find((c) =>
		c.criterion.startsWith('80% interval'),
	)?.criterion;
	const origins = (pick.per_origin ?? [])
		.map((p) => p.wape)
		.filter((v): v is number => v !== null);
	return (
		<section className={styles.wrap} aria-label="Model test summary">
			<div className={styles.top}>
				<article
					className={styles.hero}
					aria-label={rec ? 'Recommended model' : 'Best candidate'}
				>
					<div className={styles.heroHead}>
						<p className={styles.eyebrow}>
							{rec ? 'Recommended model' : 'Best candidate'}
						</p>
						<span className={rec ? styles.okChip : styles.warnChip}>
							{rec ? 'Meets every criterion' : 'Criteria not met'}
						</span>
					</div>
					<h3 className={styles.heroTitle}>{engineName(pick.engine)}</h3>
					<p className={styles.heroSub}>{pick.version_label}</p>
					<div className={styles.heroValue}>
						{pct(roll.wape)}
						<span>rolling WAPE</span>
					</div>
					<p className={styles.heroVs}>
						{base
							? `vs ${pct(base.metrics.rolling.wape)} for the best baseline (${engineName(base.engine)})`
							: 'No baseline in this experiment'}
					</p>
					<Spark values={origins} />
					{origins.length > 1 && (
						<p className={styles.muted}>
							Error at each of {origins.length} backtest origins, oldest first.
						</p>
					)}
				</article>
				<article
					className={styles.card}
					aria-label="Holdout: forecast against what happened"
				>
					<p className={styles.eyebrow}>Holdout</p>
					<h3 className={styles.cardTitle}>Forecast against what happened</h3>
					<p className={styles.muted}>
						The last {hold.n ?? '—'} months, never used to choose the model.
					</p>
					{rows === null ? (
						<p className={styles.muted}>Loading…</p>
					) : (
						<Holdout rows={rows} />
					)}
				</article>
			</div>
			<div className={styles.tiles}>
				<div className={styles.tile}>
					<span className={styles.tileLabel}>Holdout WAPE</span>
					<strong className={styles.tileValue}>{pct(hold.wape)}</strong>
					<span className={styles.tileSub}>rolling {pct(roll.wape)}</span>
				</div>
				<div className={styles.tile}>
					<span className={styles.tileLabel}>Bias</span>
					<strong className={styles.tileValue}>{pct(roll.bias)}</strong>
					<span className={styles.tileSub}>
						{roll.bias === null || roll.bias === undefined
							? 'not measured'
							: `${roll.bias > 0 ? 'over' : 'under'}-forecast${
									biasLimit !== null && biasLimit !== undefined
										? ` · limit ${pct(biasLimit, 0)}`
										: ''
								}`}
					</span>
				</div>
				<div className={styles.tile}>
					<span className={styles.tileLabel}>80% interval coverage</span>
					<strong className={styles.tileValue}>{pct(roll.coverage80, 0)}</strong>
					<span className={styles.tileSub}>
						{covGap ? covGap.replace('80% interval ', '') : 'target 80%'}
					</span>
				</div>
				<div className={styles.tile}>
					<span className={styles.tileLabel}>Data history</span>
					<strong className={styles.tileValue}>
						{pick.history ? `${pick.history.months} mo` : '—'}
					</strong>
					<span className={styles.tileSub}>
						{pick.history
							? `${mon(pick.history.first, true)} – ${mon(pick.history.last, true)}`
							: 'not recorded'}
					</span>
				</div>
			</div>
		</section>
	);
}
