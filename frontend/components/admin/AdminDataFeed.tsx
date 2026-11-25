'use client';

/* Admin → Daily data feed: the organisation's source systems receive a realistic business day every day, linked to
   the day's real market prices (Brent, Henry Hub, diesel, SOFR, EUR/USD), and an ETL run loads it into the warehouse's
   daily_feed schema with checks. This page shows the source systems and their tables, the prices with where they came
   from, the headline series read back from the warehouse, the latest rows and every run; "Run now" starts a run. */

import { PageHeader } from '@components/work/ui';
import { useCallback, useEffect, useState } from 'react';
import styles from './admin.module.css';
import { plainError } from '@lib/failText';
import { adminBrowserService } from '@core/services/browser/admin';

type Span = { rows: number; first: string | null; last: string | null } | null;
type Table = { name: string; source: Span; warehouse: Span; columns: string[] };
type System = { database: string; label: string; connected: boolean; tables: Table[] };
type Point = { date: string; value: number };
type Price = {
	series: string;
	label: string;
	unit: string;
	date: string;
	value: number;
	source_url: string | null;
	points: Point[];
};
type Run = {
	run_id: string;
	pipeline: string;
	batch_id: string | null;
	status: string;
	watermark_from: string | null;
	watermark_to: string | null;
	counts: Record<string, number>;
	checks: Record<string, unknown>;
	started_at: string;
	ended_at: string;
};
type View = {
	organisation: string;
	kind: string | null;
	now: string;
	every_seconds: number;
	warehouse: string;
	schema: string;
	currency: string;
	systems: System[];
	market: Price[];
	runs: Run[];
	headline: {
		table: string;
		measure: string;
		source_database: string;
		points: Point[];
		latest_rows: Record<string, unknown>[];
	} | null;
	state: {
		checked_at: string | null;
		last_run_at: string | null;
		running: boolean;
		last_error: string | null;
	} | null;
};

const fmt = (n: number, digits = 0) =>
	n.toLocaleString('en-GB', { maximumFractionDigits: digits, minimumFractionDigits: 0 });
const compact = (n: number) =>
	Math.abs(n) >= 1e9
		? `${fmt(n / 1e9, 2)} bn`
		: Math.abs(n) >= 1e6
			? `${fmt(n / 1e6, 2)} m`
			: Math.abs(n) >= 1e4
				? `${fmt(n / 1e3, 1)} k`
				: fmt(n, 2);
const ago = (iso: string | null | undefined, now: string) => {
	if (!iso) return 'never';
	const s = Math.max(0, Math.round((new Date(now).getTime() - new Date(iso).getTime()) / 1000));
	if (s < 60) return `${s} s ago`;
	if (s < 3600) return `${Math.round(s / 60)} min ago`;
	if (s < 86400) return `${Math.round(s / 3600)} h ago`;
	return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
};
const label = (s: string) => s.replace(/_/g, ' ');

function Line({ points, height = 120 }: { points: Point[]; height?: number }) {
	if (points.length < 2) return <p className={styles.muted}>Not enough days loaded yet.</p>;
	const w = 600;
	const vals = points.map((p) => p.value);
	const lo = Math.min(...vals);
	const hi = Math.max(...vals);
	const y = (v: number) => height - 8 - ((v - lo) / (hi - lo || 1)) * (height - 16);
	const d = points
		.map(
			(p, i) =>
				`${i ? 'L' : 'M'}${((i / (points.length - 1)) * w).toFixed(1)},${y(p.value).toFixed(1)}`,
		)
		.join(' ');
	return (
		<svg
			viewBox={`0 0 ${w} ${height}`}
			preserveAspectRatio="none"
			style={{ width: '100%', height }}
			role="img"
			aria-label={`From ${points[0].date} to ${points[points.length - 1].date}, low ${compact(lo)}, high ${compact(hi)}`}
		>
			<path
				d={d}
				fill="none"
				stroke="currentColor"
				strokeWidth={1.6}
				vectorEffect="non-scaling-stroke"
			/>
		</svg>
	);
}

export function AdminDataFeed() {
	const [v, setV] = useState<View | null>(null);
	const [error, setError] = useState<string | null>(null);
	const load = useCallback(() => {
		adminBrowserService
			.getDataFeed()
			.then(async (r) =>
				r.ok
					? r.json()
					: Promise.reject(
							new Error((await r.json().catch(() => ({}))).detail ?? 'Not available'),
						),
			)
			.then((x: View) => {
				setV(x);
				setError(null);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(() => {
		load();
		const t = setInterval(load, 10_000);
		return () => clearInterval(t);
	}, [load]);
	const running = !!v?.state?.running;
	const runNow = async () => {
		await adminBrowserService.refreshDataFeed().catch(() => undefined);
		load();
	};
	const last = v?.headline?.points.at(-1);
	return (
		<div className={styles.page}>
			<PageHeader
				title="Daily data feed"
				sub={`A developer tool for demonstration organisations: every day ${v?.organisation ?? 'the organisation'}'s simulated source systems receive a new business day, linked to the day's market prices, and it is loaded into the warehouse with checks. The data it makes is simulated, not the organisation's own.`}
				actions={
					// no feed for this kind of organisation: nothing to run, so no button (screen audit 20 Nov 2026)
					v?.kind ? (
						<button
							type="button"
							className={styles.primaryBtn}
							disabled={running}
							onClick={() => void runNow()}
						>
							{running ? 'Running…' : 'Run now'}
						</button>
					) : null
				}
			/>
			{error && <p className={styles.error}>{error}</p>}
			{!v && !error && <div className={styles.skeleton} />}
			{v && !v.kind && (
				<p className={styles.muted}>
					There is no daily feed for this kind of organisation: its data comes from its
					own source systems (Data → Sources and pipelines), so there is nothing to
					simulate here.
				</p>
			)}
			{v?.kind && (
				<>
					<section className={styles.stats} aria-label="Status">
						<div className={styles.stat}>
							<span>Kind of business</span>
							<b>{v.kind}</b>
							<span>{v.systems.length} source systems</span>
						</div>
						<div className={styles.stat}>
							<span>Last run</span>
							<b>{ago(v.state?.last_run_at, v.now)}</b>
							<span>checked every {Math.round(v.every_seconds / 60)} min</span>
						</div>
						<div className={styles.stat}>
							<span>Data up to</span>
							<b>{last?.date ?? '—'}</b>
							<span>
								in {v.warehouse}.{v.schema}
							</span>
						</div>
						<div className={styles.stat}>
							<span>{v.headline ? label(v.headline.measure) : 'Headline'}</span>
							<b>{last ? compact(last.value) : '—'}</b>
							<span>on the latest day</span>
						</div>
					</section>
					{v.state?.last_error && (
						<p className={styles.error}>Last problem: {v.state.last_error}</p>
					)}

					{v.headline && (
						<section className={styles.panel} aria-label="Headline">
							<h2>{label(v.headline.measure)} per day · last 60 days</h2>
							<p className={styles.muted}>
								Read from the warehouse table {v.headline.table}, loaded from{' '}
								{v.headline.source_database}.
							</p>
							<Line points={v.headline.points} />
						</section>
					)}

					<section className={styles.panel} aria-label="Market prices">
						<h2>Market prices the feed follows</h2>
						<div className={styles.tableWrap}>
							<table className={styles.table}>
								<thead>
									<tr>
										<th>Series</th>
										<th>Latest</th>
										<th>Published</th>
										<th>Last 60 observations</th>
										<th>Source</th>
									</tr>
								</thead>
								<tbody>
									{v.market.map((m) => (
										<tr key={m.series}>
											<td>{m.label}</td>
											<td>
												{fmt(m.value, 4)} {m.unit}
											</td>
											<td>{m.date}</td>
											<td style={{ minWidth: 140 }}>
												<Line points={m.points} height={32} />
											</td>
											<td>
												{m.source_url ? (
													<a
														href={m.source_url}
														target="_blank"
														rel="noreferrer"
													>
														{new URL(m.source_url).hostname}
													</a>
												) : (
													'—'
												)}
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					</section>

					<section className={styles.panel} aria-label="Source systems">
						<h2>Source systems</h2>
						<div className={styles.tableWrap}>
							<table className={styles.table}>
								<thead>
									<tr>
										<th>Database</th>
										<th>System</th>
										<th>Table</th>
										<th>Rows in source</th>
										<th>Rows in warehouse</th>
										<th>Days</th>
										<th>Connection</th>
									</tr>
								</thead>
								<tbody>
									{v.systems.flatMap((s) =>
										s.tables.map((t, i) => (
											<tr key={`${s.database}.${t.name}`}>
												<td>{i === 0 ? s.database : ''}</td>
												<td>{i === 0 ? s.label : ''}</td>
												<td title={t.columns.join(', ')}>{t.name}</td>
												<td>{t.source ? fmt(t.source.rows) : '—'}</td>
												<td>{t.warehouse ? fmt(t.warehouse.rows) : '—'}</td>
												<td>
													{t.source?.first
														? `${t.source.first} → ${t.source.last}`
														: '—'}
												</td>
												<td>
													{i === 0 && (
														<span className={styles.tag}>
															{s.connected ? 'connected' : 'not yet'}
														</span>
													)}
												</td>
											</tr>
										)),
									)}
								</tbody>
							</table>
						</div>
					</section>

					{v.headline && v.headline.latest_rows.length > 0 && (
						<section className={styles.panel} aria-label="Latest rows">
							<h2>Latest day in {v.headline.table}</h2>
							<div className={styles.tableWrap}>
								<table className={styles.table}>
									<thead>
										<tr>
											{Object.keys(v.headline.latest_rows[0])
												.filter(
													(k) =>
														![
															'batch_id',
															'loaded_at',
															'source_database',
														].includes(k),
												)
												.map((k) => (
													<th key={k}>{label(k)}</th>
												))}
										</tr>
									</thead>
									<tbody>
										{v.headline.latest_rows.map((r, i) => (
											<tr key={i}>
												{Object.entries(r)
													.filter(
														([k]) =>
															![
																'batch_id',
																'loaded_at',
																'source_database',
															].includes(k),
													)
													.map(([k, x]) => (
														<td key={k}>
															{typeof x === 'number'
																? fmt(x, 2)
																: String(x ?? '—')}
														</td>
													))}
											</tr>
										))}
									</tbody>
								</table>
							</div>
						</section>
					)}

					<section className={styles.panel} aria-label="Runs">
						<h2>Runs</h2>
						{v.runs.length === 0 && (
							<p className={styles.muted}>No run yet; the first check starts one.</p>
						)}
						{v.runs.length > 0 && (
							<div className={styles.tableWrap}>
								<table className={styles.table}>
									<thead>
										<tr>
											<th>Started</th>
											<th>Source system</th>
											<th>Days loaded</th>
											<th>Rows</th>
											<th>Checks</th>
											<th>Status</th>
										</tr>
									</thead>
									<tbody>
										{v.runs.map((r) => {
											const tables = Object.values(r.checks).filter(
												(c): c is Record<string, { ok?: boolean }> =>
													typeof c === 'object' &&
													c !== null &&
													'source_to_warehouse_count' in c,
											);
											const all = tables.flatMap((t) => Object.values(t));
											const ok = all.filter((c) => c.ok).length;
											return (
												<tr key={r.run_id}>
													<td>{ago(r.started_at, v.now)}</td>
													<td>{r.pipeline.replace(/^feed\./, '')}</td>
													<td>
														{r.watermark_to
															? `${r.watermark_from ? r.watermark_from.slice(0, 10) + ' → ' : 'up to '}${r.watermark_to.slice(0, 10)}`
															: '—'}
													</td>
													<td>
														{fmt(
															Object.values(r.counts).reduce(
																(a, b) => a + (Number(b) || 0),
																0,
															),
														)}
													</td>
													<td className={styles.muted}>
														{all.length
															? `${ok} / ${all.length} passed`
															: '—'}
													</td>
													<td>
														<span className={styles.tag}>
															{r.status}
														</span>
													</td>
												</tr>
											);
										})}
									</tbody>
								</table>
							</div>
						)}
					</section>
				</>
			)}
		</div>
	);
}
