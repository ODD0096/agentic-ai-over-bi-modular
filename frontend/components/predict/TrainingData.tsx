'use client';

/* The data a model version was trained and tested on: where it comes from and how it is shaped, the split into training,
   rolling backtests and the holdout, the quality gate, every monthly value with when it was known, and a CSV download.
   Every figure is a row of the stored dataset version (the same file the experiment used). */

import { prettyName, prettySource } from '@/lib/predict/format';
import { useEffect, useState } from 'react';
import { fmt, fmtDate, monthYear } from '@/components/packs/charts';
import shared from '@/components/packs/packs.module.css';
import { api } from '@/lib/predict/api';
import styles from './insights.module.css';
import base from './predict.module.css';
import { plainError } from '@/lib/failText';

type Row = {
	period: string;
	value: number;
	available_at: string | null;
	rows: number | null;
	days_observed: number | null;
	change: number | null;
	outlier: boolean;
	role: 'training' | 'backtest' | 'holdout';
};
type Training = {
	dataset: {
		id: number;
		version: string;
		created_at: string;
		file: string;
		periods: number;
		first: string;
		last: string;
		quality_status: string;
	};
	source: {
		table: string;
		measure: string | null;
		date: string;
		aggregation: string;
		semantics: string;
		per_day: boolean;
		unit: string | null;
		availability: string;
		how: string;
		source_rows: number | null;
	};
	stats: Record<string, number | null>;
	split: {
		training_until: string | null;
		backtest_origins: string[];
		holdout_from: string | null;
		note: string;
	};
	quality: { status: string; checks: { check: string; status: string; detail: string }[] };
	rows: Row[];
	used_by: {
		id: number;
		version_label: string;
		engine: string;
		status: string;
		is_baseline: boolean;
	}[];
};

const COLOR = { training: '#b9a3f0', backtest: 'var(--ff-accent)', holdout: '#e0761f' } as const;

function SeriesChart({ rows, unit }: { rows: Row[]; unit: string | null }) {
	const [tip, setTip] = useState<number | null>(null);
	if (!rows.length) return null;
	const W = 720;
	const H = 200;
	const P = { l: 56, r: 10, t: 10, b: 24 };
	const vals = rows.map((r) => r.value);
	const lo = Math.min(...vals);
	const hi = Math.max(...vals);
	const pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.05 || 1;
	const y0 = lo - pad;
	const y1 = hi + pad;
	const x = (i: number) => P.l + (i / Math.max(1, rows.length - 1)) * (W - P.l - P.r);
	const y = (v: number) => P.t + (1 - (v - y0) / (y1 - y0)) * (H - P.t - P.b);
	const ticks = [y0 + pad, (y0 + y1) / 2, y1 - pad];
	return (
		<div style={{ position: 'relative' }}>
			<svg
				viewBox={`0 0 ${W} ${H}`}
				width="100%"
				role="img"
				aria-label="Training data by month"
			>
				{ticks.map((t) => (
					<g key={t}>
						<line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke="var(--ff-chart-grid)" />
						<text
							x={P.l - 6}
							y={y(t) + 4}
							fontSize="10"
							textAnchor="end"
							fill="var(--ff-chart-label)"
						>
							{fmt(t, Math.abs(t) >= 100 ? 'number' : 'number2')}
						</text>
					</g>
				))}
				{rows.slice(1).map((r, i) => (
					<line
						key={r.period}
						x1={x(i)}
						y1={y(rows[i].value)}
						x2={x(i + 1)}
						y2={y(r.value)}
						stroke={COLOR[r.role]}
						strokeWidth={2}
					/>
				))}
				{rows.map((r, i) => (
					<circle
						key={r.period}
						cx={x(i)}
						cy={y(r.value)}
						r={r.outlier ? 5 : tip === i ? 4 : 2.5}
						fill={r.outlier ? 'var(--ff-surface)' : COLOR[r.role]}
						stroke={r.outlier ? 'var(--ff-bad-text)' : COLOR[r.role]}
						strokeWidth={r.outlier ? 2 : 1}
						onMouseEnter={() => setTip(i)}
						onMouseLeave={() => setTip(null)}
					/>
				))}
				{[0, Math.floor(rows.length / 2), rows.length - 1].map((i) => (
					<text
						key={i}
						x={x(i)}
						y={H - 6}
						fontSize="10"
						textAnchor="middle"
						fill="var(--ff-chart-label)"
					>
						{monthYear(rows[i].period)}
					</text>
				))}
			</svg>
			{tip !== null && (
				<div className={shared.tip} style={{ left: `${(x(tip) / W) * 100}%`, top: 0 }}>
					<b>{monthYear(rows[tip].period)}</b>: {fmt(rows[tip].value, 'number2')}
					{unit ? ` ${unit}` : ''} · {rows[tip].role}
					{rows[tip].outlier ? ' · outlier' : ''}
				</div>
			)}
		</div>
	);
}

export function TrainingData({ datasetId }: { datasetId: number }) {
	const [d, setD] = useState<Training | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [all, setAll] = useState(false);
	useEffect(() => {
		let live = true;
		api<Training>(`/api/predict/insights/datasets/${datasetId}`)
			.then((x) => live && setD(x))
			.catch((e: Error) => live && setErr(plainError(e)));
		return () => {
			live = false;
		};
	}, [datasetId]);
	if (err) return <p className={styles.muted}>The training data is not available: {err}</p>;
	if (!d) return <p className={styles.muted}>Loading the training data…</p>;
	const u = d.source.unit;
	const n = (v: number | null | undefined) =>
		typeof v === 'number' ? fmt(v, Math.abs(v) >= 100 ? 'number' : 'number2') : '—';
	const counts = d.rows.reduce<Record<string, number>>(
		(a, r) => ((a[r.role] = (a[r.role] ?? 0) + 1), a),
		{},
	);
	const shown = all ? d.rows : d.rows.slice(-12);
	return (
		<div
			style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
			role="region"
			aria-label="Training data"
		>
			<div className={styles.spread}>
				<span className={styles.muted}>
					<span title={`dataset version ${d.dataset.version}`}>Built</span>{' '}
					{fmtDate(d.dataset.created_at)} · {d.dataset.periods} months,{' '}
					{monthYear(d.dataset.first)} – {monthYear(d.dataset.last)}
				</span>
				<a
					className={base.btn}
					href={`/api/predict/insights/datasets/${d.dataset.id}/csv`}
					download={d.dataset.file}
				>
					Download CSV
				</a>
			</div>
			<dl className={base.kv}>
				<dt>Source</dt>
				<dd>
					{prettySource(d.source.table, d.source.measure ?? 'rows')} by{' '}
					{prettyName(d.source.date).toLowerCase()}
				</dd>
				<dt>Shaped as</dt>
				<dd>
					{d.source.how} ({d.source.semantics}
					{u ? `, ${u}` : ''}), from{' '}
					{d.source.source_rows?.toLocaleString('en-GB') ?? '—'} source rows
				</dd>
				<dt>Known at</dt>
				<dd>{d.source.availability} (a month is used only once it was known)</dd>
			</dl>
			<div className={styles.stats}>
				{[
					['Months', String(d.dataset.periods)],
					['Average', n(d.stats.mean)],
					['Lowest', n(d.stats.min)],
					['Highest', n(d.stats.max)],
					[
						'Variation (CV)',
						typeof d.stats.cv === 'number' ? `${(d.stats.cv * 100).toFixed(1)}%` : '—',
					],
					['Missing months', String(d.stats.missing_periods ?? 0)],
					['Outliers', String(d.stats.outliers ?? 0)],
				].map(([l, v]) => (
					<div key={l} className={styles.stat}>
						<span>{l}</span>
						<span>{v}</span>
					</div>
				))}
			</div>
			<SeriesChart rows={d.rows} unit={u} />
			<div className={styles.legendRow}>
				<span>
					<i className={`${styles.sw} ${styles.role_training}`} />
					Training ({counts.training ?? 0} months)
				</span>
				<span>
					<i className={`${styles.sw} ${styles.role_backtest}`} />
					Rolling backtests ({counts.backtest ?? 0}, {d.split.backtest_origins.length}{' '}
					origins)
				</span>
				<span>
					<i className={`${styles.sw} ${styles.role_holdout}`} />
					Holdout ({counts.holdout ?? 0}, from{' '}
					{d.split.holdout_from ? monthYear(d.split.holdout_from) : '—'})
				</span>
				<span>○ outlier (robust z &gt; 3.5)</span>
			</div>
			<p className={styles.hint} style={{ margin: 0 }}>
				{d.split.note}
			</p>
			<div>
				<b style={{ fontSize: '0.84rem' }}>Quality gate · {d.quality.status}</b>
				<ul className={base.checklist} style={{ marginTop: 6 }}>
					{d.quality.checks.map((c) => (
						<li key={c.check} className={base.checkRow}>
							<span>
								{c.check.replace(/_/g, ' ')}
								<br />
								<span className={base.small}>{c.detail}</span>
							</span>
							<span
								className={`${base.chip} ${base[`chip_${c.status}`] ?? base.chip_neutral}`}
							>
								{c.status}
							</span>
						</li>
					))}
				</ul>
			</div>
			<div className={shared.tableWrap}>
				<table className={shared.table}>
					<thead>
						<tr>
							<th>Month</th>
							<th className={shared.num}>Value{u ? ` (${u})` : ''}</th>
							<th className={shared.num}>Change</th>
							<th className={shared.num}>Source rows</th>
							<th className={shared.num}>Days</th>
							<th>Known at</th>
							<th>Used for</th>
						</tr>
					</thead>
					<tbody>
						{shown.map((r) => (
							<tr key={r.period}>
								<td>{monthYear(r.period)}</td>
								<td className={shared.num}>
									{n(r.value)}
									{r.outlier ? ' ○' : ''}
								</td>
								<td className={shared.num}>
									{r.change === null
										? '—'
										: `${r.change >= 0 ? '+' : ''}${(r.change * 100).toFixed(1)}%`}
								</td>
								<td className={shared.num}>
									{r.rows?.toLocaleString('en-GB') ?? '—'}
								</td>
								<td className={shared.num}>{r.days_observed ?? '—'}</td>
								<td>{r.available_at ? fmtDate(r.available_at) : '—'}</td>
								<td>
									<i className={`${styles.sw} ${styles[`role_${r.role}`]}`} />
									{r.role}
								</td>
							</tr>
						))}
					</tbody>
				</table>
			</div>
			{d.rows.length > 12 && (
				<button
					type="button"
					className={base.btn}
					onClick={() => setAll((v) => !v)}
					style={{ alignSelf: 'flex-start' }}
				>
					{all ? 'Show the last 12 months' : `Show all ${d.rows.length} months`}
				</button>
			)}
			{d.used_by.length > 0 && (
				<p className={styles.hint} style={{ margin: 0 }}>
					Used by{' '}
					{d.used_by
						.map(
							(m) =>
								`${m.version_label} (${m.engine}${m.is_baseline ? ', baseline' : ''}, ${m.status})`,
						)
						.join(' · ')}
				</p>
			)}
		</div>
	);
}
