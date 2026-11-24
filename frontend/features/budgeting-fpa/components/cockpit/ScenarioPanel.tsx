// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* Scenario Planning (FP&A cockpit): the year's Group EBITDA with the drivers the reader moves. Every figure comes from
   /api/fpa-cockpit/scenario: posted actuals, plan lines and the promoted driver model's output for the open months,
   with the arithmetic (actual to date + model) stated on the panel. A what-if is never saved to a plan version. */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { engineName, fmt, type Row } from '@/components/packs/charts';
import styles from '@/components/packs/packs.module.css';
import { LineChart, monthLabel, seriesOf, type Series } from './kit';
import x from '@/components/fpaCockpit/scenario.module.css';
import { plainError } from '@/lib/failText';

type Driver = {
	label: string;
	unit: string;
	min: number;
	max: number;
	last: number;
	sd: number;
	p10: number;
	p90: number;
	n_months: number;
	effect_plus_1sd: number;
	effect_minus_1sd: number;
};
type TableRow = {
	metric: string;
	working: number | null;
	vs_baseline: number | null;
	vs_le: number | null;
	vs_prior_le: number | null;
	vs_budget: number | null;
};
type Version = { version_id: string; version_name: string } | null;
export type ScenarioResult = {
	prediction: string;
	engine: string;
	run_at: string;
	note?: string;
	/** true when the what-if runs on the approved, deployed driver model of Predictive Studio */
	governed?: boolean;
	model_version?: string | null;
	backtest?: { wape_pct: number; n_origins: number };
	year: number;
	closed_months: string[];
	open_months: string[];
	versions: { bud: Version; le: Version; le_prev: Version };
	drivers: Driver[];
	presets: Record<string, Record<string, number>>;
	presets_how: string;
	how: Record<string, string>;
	monthly: Row[];
	rows: TableRow[];
	totals: {
		actual_to_date: number | null;
		model_open_months: number;
		fy_working: number | null;
		fy_baseline: number | null;
		fy_budget: number | null;
		fy_le: number | null;
		fy_prior_le: number | null;
		fy_best: number | null;
		fy_worst: number | null;
		vs_baseline: number | null;
		vs_le: number | null;
		vs_prior_le: number | null;
		vs_budget: number | null;
	};
};

const API = '/api/fpa-cockpit/scenario';
const PRESETS = ['Baseline', 'Best case', 'Worst case'] as const;

async function readError(res: Response): Promise<string> {
	try {
		const body = await res.json();
		const d = body.detail;
		if (typeof d === 'string') return d;
		if (d && typeof d.message === 'string') return d.message;
	} catch {
		/* keep the status */
	}
	return `The scenario could not be read (${res.status}).`;
}

/** A signed change in USD m: + for up, − for down. */
const signed = (v: number | null | undefined) =>
	v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${fmt(v, 'number1')}`;
const tone = (v: number | null | undefined) =>
	v === null || v === undefined || Math.abs(v) < 0.05 ? x.flat : v > 0 ? x.good : x.bad;
/** The working figure against a comparator, in %: (working − comparator) / |comparator|. */
const pctVs = (w: number | null | undefined, ref: number | null | undefined) =>
	w === null || w === undefined || !ref ? null : ((w - ref) / Math.abs(ref)) * 100;
const pctText = (v: number | null) => (v === null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`);
const pctTone = (v: number | null) =>
	v === null || Math.abs(v) < 0.005 ? x.flat : v > 0 ? x.good : x.bad;
const SCALE = ['Very low', 'Low', 'Mid', 'High', 'Very high'];
/** The P&L lines of the reference screen the driver model does not forecast: shown as labelled empty rows. */
const NOT_CONNECTED = [
	{ metric: 'Revenue', unit: 'USD m' },
	{ metric: 'Costs (revenue − EBITDA)', unit: 'USD m' },
	{ metric: 'EBITDA margin', unit: '%' },
];
/** The decimals a driver's figures need: one tenth of its standard deviation stays visible. */
const places = (d: Driver) =>
	Math.min(4, Math.max(0, Math.ceil(-Math.log10(Math.max(d.sd, 1e-6) / 10))));
const shown = (d: Driver, v: number) =>
	v.toLocaleString('en', { maximumFractionDigits: places(d) });

export function ScenarioPanel() {
	const [base, setBase] = useState<ScenarioResult | null>(null);
	const [result, setResult] = useState<ScenarioResult | null>(null);
	const [values, setValues] = useState<Record<string, number>>({});
	const [preset, setPreset] = useState<string | null>('Baseline');
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
	const seq = useRef(0);

	useEffect(() => {
		let live = true;
		fetch(API, { cache: 'no-store' })
			.then(async (res) => {
				if (!res.ok) throw new Error(await readError(res));
				return res.json() as Promise<ScenarioResult>;
			})
			.then((d) => {
				if (!live) return;
				setBase(d);
				setResult(d);
				setValues(d.presets.Baseline ?? {});
			})
			.catch((e: Error) => live && setError(plainError(e)));
		return () => {
			live = false;
			if (timer.current) clearTimeout(timer.current);
		};
	}, []);

	const run = useCallback((drivers: Record<string, number>) => {
		if (timer.current) clearTimeout(timer.current);
		timer.current = setTimeout(async () => {
			const n = ++seq.current;
			setBusy(true);
			try {
				const res = await fetch(API, {
					method: 'POST',
					cache: 'no-store',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ drivers }),
				});
				if (!res.ok) throw new Error(await readError(res));
				const d = (await res.json()) as ScenarioResult;
				if (n === seq.current) {
					setResult(d);
					setError(null);
				}
			} catch (e) {
				if (n === seq.current) setError((e as Error).message);
			} finally {
				if (n === seq.current) setBusy(false);
			}
		}, 280);
	}, []);

	const choose = (name: string) => {
		if (!base) return;
		const v = base.presets[name] ?? {};
		setValues(v);
		setPreset(name);
		if (name === 'Baseline') {
			// the baseline is the first answer: no what-if to compute
			if (timer.current) clearTimeout(timer.current);
			seq.current++;
			setResult(base);
			setBusy(false);
		} else run(v);
	};
	const move = (label: string, v: number) => {
		const next = { ...values, [label]: v };
		setValues(next);
		setPreset(null);
		run(next);
	};

	const r = result;
	const [hidden, setHidden] = useState(false);
	const [open, setOpen] = useState(true);
	const series = useMemo<Series[]>(() => {
		const rows = r?.monthly ?? [];
		return [
			{ name: 'Actual', points: seriesOf(rows, 'Actual'), color: 'var(--c-ink)' },
			{
				name: 'Working',
				points: seriesOf(rows, 'Working forecast'),
				color: 'var(--c-accent-line)',
			},
			{
				name: 'Best case',
				points: seriesOf(rows, 'Best case'),
				color: 'var(--c-ink-2)',
				dashed: true,
			},
			{
				name: 'Worst case',
				points: seriesOf(rows, 'Worst case'),
				color: 'var(--c-muted)',
				dashed: true,
			},
		];
	}, [r]);

	if (error && !r) return <p className={styles.empty}>{error}</p>;
	if (!r || !base) return <div className={styles.skeleton} aria-busy="true" />;
	const t = r.totals;
	const best = series[2].points;
	const worst = series[3].points;
	const band = {
		lo: best.map((p, i) => ({ x: p.x, y: Math.min(p.y ?? 0, worst[i]?.y ?? p.y ?? 0) })),
		hi: best.map((p, i) => ({ x: p.x, y: Math.max(p.y ?? 0, worst[i]?.y ?? p.y ?? 0) })),
		color: 'var(--c-accent-soft)',
		label: 'Range between the cases',
	};
	const lastClosed = r.closed_months[r.closed_months.length - 1];
	const span = (ms: string[]) =>
		ms.length ? `${monthLabel(ms[0])}–${monthLabel(ms[ms.length - 1])}` : '';
	const vsBase = pctVs(t.fy_working, t.fy_baseline);
	const vsPrior = pctVs(t.fy_working, t.fy_prior_le);
	const vsPlan = pctVs(t.fy_working, t.fy_budget);
	const ask = `What drives the FY${r.year} Group EBITDA scenario, and which driver moves it most?`;

	return (
		<div className={x.tokens} aria-busy={busy}>
			<div className={x.head}>
				<h2 className={x.headTitle}>What-if on FY{r.year} · Group EBITDA</h2>
				<span className={x.headSub}>
					Group EBITDA · actual {span(r.closed_months)} + the driver model (a what-if, not
					an approved forecast) {span(r.open_months)} · USD m
				</span>
			</div>
			<div className={x.metric} title="The driver model forecasts Group EBITDA only">
				EBITDA
			</div>
			<div className={`${x.wrap} ${hidden ? x.wrapHidden : ''}`}>
				<section className={x.card} aria-label="P&L variances">
					<div className={x.cardTop}>
						<h3 className={x.cardTitle}>P&amp;L variances</h3>
						<span className={x.version}>
							{r.versions.le?.version_name ??
								r.versions.le?.version_id ??
								'Latest estimate'}{' '}
							(working)
							{hidden && (
								<>
									{' · '}
									<button
										type="button"
										className={x.textBtn}
										onClick={() => setHidden(false)}
									>
										Show drivers
									</button>
								</>
							)}
						</span>
					</div>
					<div className={x.tableWrap}>
						<table className={x.table}>
							<thead>
								<tr>
									<th>Metric</th>
									<th>Working forecast</th>
									<th>vs. baseline</th>
									<th title={r.versions.le_prev?.version_name}>
										vs. prior forecast
									</th>
									<th title={r.versions.bud?.version_name}>vs. plan</th>
								</tr>
							</thead>
							<tbody>
								<tr>
									<td>
										<button
											type="button"
											className={x.rowBtn}
											aria-expanded={open}
											onClick={() => setOpen((o) => !o)}
										>
											<span className={x.caret}>{open ? '▾' : '▸'}</span>
											<span className={x.metricName}>EBITDA</span>
											<span className={x.unit}>USD m</span>
										</button>
									</td>
									<td className={x.working}>{fmt(t.fy_working, 'number')}</td>
									<td>
										{fmt(t.fy_baseline, 'number')}
										<span className={`${x.pct} ${pctTone(vsBase)}`}>
											{pctText(vsBase)}
										</span>
									</td>
									<td>
										{fmt(t.fy_prior_le, 'number')}
										<span className={`${x.pct} ${pctTone(vsPrior)}`}>
											{pctText(vsPrior)}
										</span>
									</td>
									<td>
										{fmt(t.fy_budget, 'number')}
										<span className={`${x.pct} ${pctTone(vsPlan)}`}>
											{pctText(vsPlan)}
										</span>
									</td>
								</tr>
								{open && (
									<tr className={x.expanded}>
										<td colSpan={5}>
											<LineChart
												series={series}
												band={band}
												today={lastClosed}
												height={240}
												unit="USD m"
											/>
											<div className={x.cases}>
												{(
													[
														['Working', t.fy_working],
														['Best case', t.fy_best],
														['Baseline', t.fy_baseline],
														['Worst case', t.fy_worst],
													] as const
												).map(([label, v]) => (
													<div key={label}>
														<span className={x.caseLabel}>{label}</span>
														<span className={x.caseVal}>
															{fmt(v, 'number')}
														</span>
													</div>
												))}
											</div>
										</td>
									</tr>
								)}
								{r.rows.slice(0, -1).map((row) => (
									<tr key={row.metric}>
										<td>
											<span className={x.caret} />
											{row.metric}
										</td>
										<td>{fmt(row.working, 'number1')}</td>
										<td className={tone(row.vs_baseline)}>
											{signed(row.vs_baseline)}
										</td>
										<td className={tone(row.vs_prior_le)}>
											{signed(row.vs_prior_le)}
										</td>
										<td className={tone(row.vs_budget)}>
											{signed(row.vs_budget)}
										</td>
									</tr>
								))}
								{NOT_CONNECTED.map((m) => (
									<tr key={m.metric}>
										<td>
											<span className={x.caret}>▸</span>
											<span className={x.metricName}>{m.metric}</span>
											<span className={x.unit}>{m.unit}</span>
										</td>
										<td colSpan={4} className={x.slotCell} role="status">
											<b>Not connected yet</b> · no approved driver model for
											this line in the forecast engine
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
					<p className={x.foot}>
						Full year = actual {span(r.closed_months)} +{' '}
						{r.governed
							? `the approved ${engineName(r.engine)} model ${r.model_version ?? ''}`
							: `the demo ${engineName(r.engine)} model (not approved)`}{' '}
						{span(r.open_months)}. Baseline = the same model with every driver at its
						last value; working = the same model with the drivers you set. Prior
						forecast = {r.versions.le_prev?.version_id ?? 'the prior LE'}, plan ={' '}
						{r.versions.bud?.version_id ?? 'the budget'}. % = (working − comparator) /
						comparator. {r.presets_how}
					</p>
				</section>

				{!hidden && (
					<aside className={`${x.card} ${x.side}`} aria-label="Scenario drivers">
						<div className={x.sideTop}>
							<button
								type="button"
								className={x.textBtn}
								onClick={() => setHidden(true)}
							>
								Hide
							</button>
							<span>What-if · never changes official versions</span>
						</div>
						<div className={x.tabs}>
							<span className={x.tabOn} aria-current="true">
								Drivers
							</span>
							<a className={x.tab} href={`/chat?ask=${encodeURIComponent(ask)}`}>
								Scenario chat
							</a>
						</div>
						<div className={x.presets} role="group" aria-label="Presets">
							{PRESETS.map((p) => (
								<button
									key={p}
									type="button"
									className={preset === p ? x.presetOn : x.preset}
									aria-pressed={preset === p}
									onClick={() => choose(p)}
								>
									{p}
								</button>
							))}
						</div>
						<div className={x.secHead}>
							<h3 className={x.secTitle}>Drivers</h3>
							<button
								type="button"
								className={x.textBtn}
								onClick={() => choose('Baseline')}
							>
								Reset
							</button>
						</div>
						{r.drivers.map((d) => {
							const v = values[d.label] ?? d.last;
							const step = Math.max((d.max - d.min) / 200, 10 ** -places(d));
							const id = `scn-${d.label.replace(/\W+/g, '-')}`;
							const at = d.max > d.min ? ((v - d.min) / (d.max - d.min)) * 100 : 50;
							return (
								<div key={d.label} className={x.driver}>
									<div className={x.driverHead}>
										<label htmlFor={id} className={x.driverName}>
											{d.label}
											<span className={x.unit}>({d.unit})</span>
										</label>
										<span
											className={x.effect}
											title="Change in the open months' EBITDA when this driver moves one standard deviation up / down"
										>
											±1 SD {signed(d.effect_plus_1sd)} /{' '}
											{signed(d.effect_minus_1sd)}
										</span>
									</div>
									<div className={x.marks}>
										<span>{shown(d, d.min)}</span>
										<span>last {shown(d, d.last)}</span>
										<span>{shown(d, d.max)}</span>
									</div>
									<div className={x.slider}>
										<div className={x.track}>
											<div className={x.fill} style={{ width: `${at}%` }} />
										</div>
										<input
											id={id}
											type="range"
											min={d.min}
											max={d.max}
											step={step}
											value={v}
											onChange={(e) => move(d.label, Number(e.target.value))}
											className={x.range}
											aria-valuetext={`${shown(d, v)} ${d.unit}`}
										/>
										<span
											className={x.badge}
											style={{
												left: `clamp(22px, ${at}%, calc(100% - 22px))`,
											}}
										>
											{shown(d, v)}
										</span>
									</div>
									<div className={x.scale} aria-hidden="true">
										{SCALE.map((s) => (
											<span key={s}>{s}</span>
										))}
									</div>
								</div>
							);
						})}
						<div className={x.workBox} role="status" aria-live="polite">
							<span className={x.workLabel}>EBITDA working</span>
							<span className={x.workVal}>{fmt(t.fy_working, 'number')}</span>
							<span className={`${x.pct} ${pctTone(vsBase)}`}>
								{pctText(vsBase)} vs baseline
							</span>
						</div>
						{error && <p className={styles.error}>{error}</p>}
						<p className={x.foot}>
							{r.note ?? ''} Model run {r.run_at.slice(0, 10)}
							{r.backtest
								? ` · back-test WAPE ${fmt(r.backtest.wape_pct, 'number2')}% over ${r.backtest.n_origins} origins`
								: ''}
							. A what-if is not saved and changes no plan version; saving a scenario
							or sending it to a decision is not connected yet.
						</p>
					</aside>
				)}
			</div>
		</div>
	);
}
