'use client';

/* Scenario Planning (owner, 19 Nov 2026: "yes, as a what-if; improve the model; add what-ifs"): the driver bridge.
   Left: the FP&A team's named scenarios (kept in the warehouse) and a slider per driver (% of its latest month).
   Middle, in the spotlight: the next twelve months of Group EBITDA, finance's plan path against the what-if, with the
   result in figures. Right: the bridge from the plan to the what-if, driver by driver, each with its arithmetic.
   Every figure comes from /api/fpa-cockpit/bridge (rows and arithmetic stated there); a what-if is never written to a
   plan version. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '@/lib/predict/api';
import { fmt, LineChart, monthYear, WaterfallColumns, type Row } from './charts';
import styles from './packs.module.css';
import { plainError } from '@/lib/failText';

type Preset = {
	id: string;
	name: string;
	description: string;
	owner: string;
	changes: Record<string, number>;
};
type Driver = {
	driver: string;
	change_pct: number;
	from: number | null;
	to: number | null;
	unit: string;
	effect: number;
	how: string;
};
type Bridge = {
	last_month: string;
	year: number;
	versions: { le: string; bud_next: string; bud: string };
	actual: { month: string; value: number }[];
	pass_through: { slope: number | null; r2: number | null; n: number };
	presets: Preset[];
	limit_pct: number;
	path: { month: string; plan: number; scenario: number; change: number }[];
	by_driver: Driver[];
	totals: {
		next12_plan: number;
		next12_scenario: number;
		next12_change: number;
		fy_this_plan: number;
		fy_this_scenario: number;
		next_year_months: number;
		next_year_plan: number;
		next_year_scenario: number;
	};
};

const signed = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${fmt(Math.abs(v), 'number')}`;
const pctOf = (a: number, b: number) =>
	b
		? `${a - b > 0 ? '+' : a - b < 0 ? '−' : ''}${Math.abs(((a - b) / Math.abs(b)) * 100).toFixed(1)}%`
		: '';
const unitValue = (v: number | null, unit: string) =>
	v === null ? '—' : `${v.toFixed(unit === 'kboe/d' || unit === 'index' ? 1 : 2)} ${unit}`;

export function ScenarioBridge() {
	const [data, setData] = useState<Bridge | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [changes, setChanges] = useState<Record<string, number>>({});
	const [preset, setPreset] = useState<string | null>(null);
	const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

	// the baseline once, then each change of the drivers (debounced) as a what-if
	useEffect(() => {
		let live = true;
		const ask = () =>
			api<Bridge>(
				'/api/fpa-cockpit/bridge',
				Object.keys(changes).length ? { method: 'POST', body: { changes } } : undefined,
			)
				.then((d) => live && setData(d))
				.catch((e: Error) => live && setErr(plainError(e)));
		timer.current = setTimeout(ask, Object.keys(changes).length ? 250 : 0);
		return () => {
			live = false;
			if (timer.current) clearTimeout(timer.current);
		};
	}, [changes]);

	const chartRows: Row[] = useMemo(() => {
		if (!data) return [];
		const last = data.actual[data.actual.length - 1];
		return [
			...data.actual.map((a) => ({ x: a.month, series: 'Actual', value: a.value })),
			...(last
				? [
						{ x: last.month, series: 'Plan path', value: last.value },
						{ x: last.month, series: 'What-if', value: last.value },
					]
				: []),
			...data.path.flatMap((p) => [
				{ x: p.month, series: 'Plan path', value: p.plan },
				{ x: p.month, series: 'What-if', value: p.scenario },
			]),
		];
	}, [data]);

	if (err) return <p className={styles.empty}>Scenario Planning could not be read: {err}</p>;
	if (!data) return <p className={styles.empty}>Reading the plan path and the drivers…</p>;
	const t = data.totals;
	const moved = Object.keys(changes).length > 0;
	const bridgeRows: Row[] = [
		{ step: 'Plan path', value: t.next12_plan, kind: 'start' },
		...data.by_driver
			.filter((d) => d.effect)
			.map((d) => ({ step: d.driver, value: d.effect, kind: 'delta' })),
		{ step: 'What-if', value: t.next12_scenario, kind: 'end' },
	];
	const first = data.path[0]?.month ?? '';
	const lastM = data.path[data.path.length - 1]?.month ?? '';
	const set = (k: string, v: number) => {
		setPreset(null);
		setChanges((c) => {
			const n = { ...c };
			if (v) n[k] = v;
			else delete n[k];
			return n;
		});
	};

	return (
		<div className={styles.sb}>
			<aside className={styles.sbLeft} aria-label="What-if">
				<div className={styles.mxQ}>
					<b>Pick a what-if</b>
					<span>
						The FP&amp;A team&apos;s scenarios; a planning assumption each, not a
						forecast.
					</span>
				</div>
				<div className={styles.sbPresets} role="radiogroup" aria-label="Scenario">
					{data.presets.map((p) => (
						<button
							key={p.id}
							type="button"
							role="radio"
							aria-checked={preset === p.id}
							className={preset === p.id ? styles.sbPresetOn : styles.sbPreset}
							onClick={() => {
								setPreset(p.id);
								setChanges(p.changes);
							}}
							title={`${p.description} · kept by ${p.owner}`}
						>
							<b>{p.name}</b>
							<span>
								{Object.entries(p.changes)
									.map(([k, v]) => `${k} ${v > 0 ? '+' : '−'}${Math.abs(v)}%`)
									.join(' · ')}
							</span>
						</button>
					))}
				</div>
				<div className={styles.sbDriversHead}>
					<b>Or move the drivers</b>
					{moved ? (
						<button
							type="button"
							className={styles.mxChip}
							onClick={() => {
								setPreset(null);
								setChanges({});
							}}
						>
							Reset
						</button>
					) : null}
				</div>
				<div className={styles.sbDrivers}>
					{data.by_driver.map((d) => {
						const v = changes[d.driver] ?? 0;
						return (
							<label key={d.driver} className={styles.sbDriver}>
								<span className={styles.sbDriverTop}>
									<b>{d.driver}</b>
									<span
										className={
											v
												? d.effect >= 0
													? styles.good
													: styles.bad
												: undefined
										}
									>
										{v > 0 ? '+' : v < 0 ? '−' : ''}
										{Math.abs(v)}%
									</span>
								</span>
								<input
									type="range"
									min={-data.limit_pct}
									max={data.limit_pct}
									step={1}
									value={v}
									aria-label={`${d.driver}, % change`}
									onChange={(e) => set(d.driver, Number(e.target.value))}
								/>
								<small>
									{unitValue(d.from, d.unit)}
									{v ? ` → ${unitValue(d.to, d.unit)}` : ' now'}
								</small>
							</label>
						);
					})}
				</div>
			</aside>

			<section className={styles.sbMain} aria-label="Next twelve months">
				<div className={styles.sbHero}>
					<div>
						<small>
							Group EBITDA, next 12 months · {monthYear(first)} – {monthYear(lastM)}
						</small>
						<b>{fmt(t.next12_scenario, 'number')}</b>
						<span className={t.next12_change >= 0 ? styles.good : styles.bad}>
							{moved
								? `${signed(t.next12_change)} (${pctOf(t.next12_scenario, t.next12_plan)}) vs the plan path`
								: 'the plan path, no driver moved'}
						</span>
					</div>
					<div>
						<small>FY {data.year} lands at</small>
						<b>{fmt(t.fy_this_scenario, 'number')}</b>
						<span
							className={
								t.fy_this_scenario - t.fy_this_plan >= 0 ? styles.good : styles.bad
							}
						>
							{moved
								? `${signed(t.fy_this_scenario - t.fy_this_plan)} vs ${data.versions.le}`
								: data.versions.le}
						</span>
					</div>
					<div>
						<small>
							FY {data.year + 1}, first {t.next_year_months} months
						</small>
						<b>{fmt(t.next_year_scenario, 'number')}</b>
						<span
							className={
								t.next_year_scenario - t.next_year_plan >= 0
									? styles.good
									: styles.bad
							}
						>
							{moved
								? `${signed(t.next_year_scenario - t.next_year_plan)} vs ${data.versions.bud_next}`
								: `${data.versions.bud_next} (draft)`}
						</span>
					</div>
				</div>
				<div className={styles.sbChart}>
					<LineChart
						rows={chartRows}
						f="number"
						dashed={['Plan path']}
						order={['Actual', 'What-if', 'Plan path']}
						colors={{
							Actual: 'var(--ff-series-1)',
							'What-if': 'var(--ff-series-2)',
							'Plan path': 'var(--ff-series-6)',
						}}
						split={data.last_month}
						cmpSeries=""
					/>
				</div>
				<p className={styles.mxNote}>
					Plan path: {data.versions.le} for the rest of {data.year},{' '}
					{data.versions.bud_next} (draft) for {data.year + 1}. USD m. A what-if is never
					written to a plan version.
				</p>
			</section>

			<aside className={styles.sbRight} aria-label="What moves the result">
				<div className={styles.mxQ}>
					<b>What moves the result</b>
					<span>
						From the plan path to the what-if, driver by driver, next 12 months.
					</span>
				</div>
				<div className={styles.sbBridge}>
					<WaterfallColumns rows={bridgeRows} f="number" />
				</div>
				<ul className={styles.sbHow}>
					{data.by_driver
						.filter((d) => d.effect)
						.map((d) => (
							<li key={d.driver}>
								<b>
									{d.driver} {signed(d.effect)}
								</b>{' '}
								{d.how}
								{d.driver === 'Brent' && data.pass_through.slope !== null
									? ` (pass-through ${data.pass_through.slope.toFixed(2)} USD per boe per USD/bbl, measured over ${data.pass_through.n} months; a loose fit, R² ${(data.pass_through.r2 ?? 0).toFixed(2)})`
									: ''}
								.
							</li>
						))}
					{!moved ? <li>Pick a scenario or move a driver to see the bridge.</li> : null}
				</ul>
				{moved ? (
					<WhatIfInsight
						changes={changes}
						label={data.presets.find((p) => p.id === preset)?.name ?? ''}
					/>
				) : null}
			</aside>
		</div>
	);
}

type Graded = { text: string; grounded: boolean };
type Insight = {
	headline: Graded;
	findings: (Graded & { title: string })[];
	actions: (Graded & { owner: string })[];
};

/** AI Insights on the what-if shown, on request (each one is an analysis run): the tile analyst's reading of the
 *  bridge's result, every figure checked against it. */
function WhatIfInsight({ changes, label }: { changes: Record<string, number>; label: string }) {
	const key = JSON.stringify(changes);
	const [got, setGot] = useState<{ key: string; out: Insight | null; err: string | null } | null>(
		null,
	);
	const [busy, setBusy] = useState(false);
	const out = got?.key === key ? got.out : null;
	const err = got?.key === key ? got.err : null;
	return (
		<section className={styles.sbAi} aria-label="AI Insights on this what-if">
			<div className={styles.mxAiHead}>
				<h4>AI Insights</h4>
				{!out ? (
					<button
						type="button"
						className={styles.mxChip}
						disabled={busy}
						onClick={() => {
							setBusy(true);
							api<Insight>('/api/fpa-cockpit/bridge/insight', {
								method: 'POST',
								body: { changes, label },
							})
								.then(
									(o) => setGot({ key, out: o, err: null }),
									(e: Error) => setGot({ key, out: null, err: e.message }),
								)
								.finally(() => setBusy(false));
						}}
					>
						{busy ? 'Reading the what-if…' : 'Explain this what-if'}
					</button>
				) : null}
			</div>
			{err ? <p className={styles.mxNote}>The analysis could not be written: {err}</p> : null}
			{out ? (
				<>
					<p className={styles.mxAiLead}>{out.headline.text}</p>
					<ul className={styles.mxAiList}>
						{out.findings.slice(0, 3).map((f, i) => (
							<li key={i}>
								<b>{f.title}</b> {f.text}
							</li>
						))}
					</ul>
					<h4>AI recommendation</h4>
					<ul className={styles.mxAiList}>
						{out.actions.slice(0, 3).map((a, i) => (
							<li key={i}>
								{a.text}
								{a.owner ? <small> · {a.owner}</small> : null}
							</li>
						))}
					</ul>
					<p className={styles.mxNote}>AI proposes, a person decides.</p>
				</>
			) : null}
		</section>
	);
}
