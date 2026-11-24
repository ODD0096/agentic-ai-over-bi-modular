'use client';

/* The SHAP tab of the driver analysis (owner, 19 Nov 2026: "driver analysis on correlation tests, SHAP etc., per
   period and overall"; the earlier forecast card's Drivers tab, predict/DriversTab.tsx, is the source): the stored
   explanation of an approved forecast run, calculated once after the run (predict/explain.py) and only read here.
   Overall: each input's average |SHAP| over the months, coloured by whether it pushed up or down on average. One
   month: each input's SHAP contribution, from the model's baseline to that month's value. SHAP explains the governed
   model's forecast of its own target, not the dashboard's metric: the note says which model and target. */

import { useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/predict/api';
import { fmt, monthYear } from './charts';
import styles from './packs.module.css';
import { plainError } from '@/lib/failText';

type Run = { run_id: number; name: string; unit: string | null; version: string; engine: string };
type Driver = { id: number; name: string; mean_absolute?: number; mean_signed?: number };
type Period = {
	period: string;
	kind: 'history' | 'forecast';
	baseline: number;
	value: number;
	contributions: Record<string, number>;
};
type Explanation = {
	status: 'queued' | 'running' | 'ready' | 'failed' | 'unavailable';
	error?: string | null;
	method?: string;
	kind?: 'shap' | 'components' | 'change';
	unit?: string | null;
	drivers?: Driver[];
	periods?: Period[];
};

const ALL = 'all';

export function ShapDrivers({ prediction }: { prediction?: string } = {}) {
	const [runs, setRuns] = useState<Run[] | null>(null);
	const [runId, setRunId] = useState<number | null>(null);
	const [x, setX] = useState<Explanation | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [period, setPeriod] = useState(ALL);
	useEffect(() => {
		let live = true;
		api<{ runs: Run[] }>('/api/predict/insights/official-runs')
			.then((d) => {
				if (!live) return;
				// for one metric: only the run of that metric's prediction
				const runs = prediction ? d.runs.filter((r) => r.name === prediction) : d.runs;
				setRuns(runs);
				setRunId(runs[0]?.run_id ?? null);
			})
			.catch((e: Error) => live && setErr(plainError(e)));
		return () => {
			live = false;
		};
	}, [prediction]);
	useEffect(() => {
		if (runId === null) return;
		let live = true;
		let timer: ReturnType<typeof setTimeout> | undefined;
		const read = () =>
			api<Explanation>(`/api/predict/insights/runs/${runId}/explanation`)
				.then((d) => {
					if (!live) return;
					setX(d);
					if (d.status === 'queued' || d.status === 'running')
						timer = setTimeout(read, 4000);
				})
				.catch((e: Error) => live && setErr(plainError(e)));
		void read();
		return () => {
			live = false;
			if (timer) clearTimeout(timer);
		};
	}, [runId]);
	const drivers = useMemo(() => x?.drivers ?? [], [x]);
	const periods = useMemo(() => x?.periods ?? [], [x]);

	if (err) return <p className={styles.empty}>The SHAP explanation could not be read: {err}</p>;
	if (!runs) return <p className={styles.empty}>Reading the approved models…</p>;
	if (!runs.length)
		return (
			<p className={styles.empty}>
				{prediction
					? `No SHAP explanation for ${prediction} yet: its model has no approved, deployed run. It appears here once one is deployed.`
					: 'No approved forecast model yet, so no SHAP explanation. It appears here once a model is approved and deployed.'}
			</p>
		);
	const run = runs.find((r) => r.run_id === runId) ?? runs[0]!;
	const unit = x?.unit ?? run.unit ?? '';
	const sel = periods.find((p) => p.period === period) ?? null;
	const items = sel
		? drivers
				.map((d) => ({ d, v: sel.contributions[String(d.id)] ?? 0 }))
				.sort((a, b) => Math.abs(b.v) - Math.abs(a.v))
		: drivers
				.map((d) => ({ d, v: d.mean_absolute ?? 0, sign: d.mean_signed ?? 0 }))
				.sort((a, b) => b.v - a.v);
	const big = Math.max(...items.map((i) => Math.abs(i.v)), 1e-9);
	// SHAP values are often small: two decimals below 10, one below 100
	const sh = (v: number) =>
		Math.abs(v) >= 100 ? fmt(v, 'number') : v.toFixed(Math.abs(v) >= 10 ? 1 : 2);
	const value = (v: number) => `${sh(v)}${unit ? ` ${unit}` : ''}`;
	return (
		<>
			<div className={styles.daHead}>
				{runs.length > 1 ? (
					<select
						className={styles.daSelect}
						aria-label="Model"
						value={run.run_id}
						onChange={(e) => {
							setX(null);
							setPeriod(ALL);
							setRunId(Number(e.target.value));
						}}
					>
						{runs.map((r) => (
							<option key={r.run_id} value={r.run_id}>
								{r.name}
							</option>
						))}
					</select>
				) : (
					<b className={styles.daModel}>{run.name}</b>
				)}
				{periods.length ? (
					<select
						className={styles.daSelect}
						aria-label="Period"
						value={period}
						onChange={(e) => setPeriod(e.target.value)}
					>
						<option value={ALL}>All months (average)</option>
						{periods.map((p) => (
							<option key={p.period} value={p.period}>
								{monthYear(p.period)} ·{' '}
								{p.kind === 'forecast' ? 'forecast' : 'actual'}
							</option>
						))}
					</select>
				) : null}
			</div>
			{!x ? (
				<p className={styles.empty}>Reading the explanation…</p>
			) : x.status === 'queued' || x.status === 'running' ? (
				<p className={styles.empty} role="status">
					Calculating the SHAP explanation of this forecast run (stored once ready)…
				</p>
			) : x.status !== 'ready' ? (
				<p className={styles.empty} role="alert">
					No SHAP explanation for this run{x.error ? `: ${x.error}` : '.'}
				</p>
			) : (
				<div className={`${styles.rows} ${styles.rowsDiverging}`}>
					{items.map((i) => {
						const signed = 'sign' in i ? (i.sign as number) : i.v;
						const w = Math.max((Math.abs(i.v) / big) * 50, 0.8);
						return (
							<div
								key={i.d.id}
								className={styles.row}
								title={
									sel
										? `${i.d.name}: ${i.v > 0 ? '+' : ''}${value(i.v)} in ${monthYear(sel.period)}`
										: `${i.d.name}: average |SHAP| ${value(i.v)}, on average ${signed >= 0 ? 'up' : 'down'} ${value(Math.abs(signed))}`
								}
							>
								<span className={styles.rowLabel}>{i.d.name}</span>
								<span className={styles.track}>
									<i className={styles.zero} style={{ left: '50%' }} />
									<i
										className={`${styles.bar} ${signed >= 0 ? styles.daPos : styles.daNeg}`}
										style={{
											left: signed < 0 ? `${50 - w}%` : '50%',
											width: `${w}%`,
										}}
									/>
								</span>
								<span className={styles.rowVal}>
									{sel ? (i.v > 0 ? '+' : '') : ''}
									{sh(i.v)}
								</span>
							</div>
						);
					})}
					<p className={styles.daNote}>
						{sel
							? `${monthYear(sel.period)}: baseline ${value(sel.baseline)} + contributions = ${value(sel.value)}.`
							: `Average absolute SHAP contribution per month (${unit || 'target unit'}); dark = pushes the forecast up on average, grey = down.`}{' '}
						SHAP of the approved model {run.version} ({run.engine}) for {run.name}
						{prediction ? '.' : ', not of EBITDA itself.'}
					</p>
				</div>
			)}
		</>
	);
}
