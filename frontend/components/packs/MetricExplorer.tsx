'use client';

/* The forecast by metric (owner, 19 Nov 2026: "one long block; the graph changes when I click a metric; filters in the
   graph such as vs plan; the current month in the middle and the right 50% the forecast"; then "show everything on
   this screen instead of a pop-up: the selection of models and their statistics, the drivers, AI insights and
   recommendations", after the owner's photos of the earlier forecast card).

   Left: the metrics as rows; click one. Middle: its candidate models (accuracy, RMSE, WAPE, the promoted one's
   forecast), then four tabs — Trend (thirteen months with the current month in the middle: actuals left, forecasts
   right; comparisons that switch on and off), Drivers (which drivers move with the metric: correlation, sensitivity,
   SHAP), Accuracy & back-test (WAPE of each candidate at every rolling origin), Assumptions & lineage (the run
   the forecast comes from). Right: AI Insights and the recommendation for that metric, written from the tile's rows
   for that metric (`focus`) and checked against them.

   Every figure is a row of the tile (part metric · series · candidate · driver · driver_series · backtest · lineage);
   a rescaled driver line and a percentage change are arithmetic stated on the face. */

import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api } from '@/lib/predict/api';
import { uiLang } from '@/lib/i18n/lang';
import {
	DriverAnalysis,
	engineName,
	fmt,
	LineChart,
	monthYear,
	type Fmt,
	type Row,
} from './charts';
import styles from './packs.module.css';
import { plainError } from '@/lib/failText';

/** The dashboard a tile is drawn on, for a tile that reads its own analysis (PackDashboard provides it). */
export const DashContext = createContext<{
	dashId: string;
	period: string;
	filters: string;
	/** another tile's rows on the same dashboard (a detail tile the block reads) */
	tileRows?: (id: string) => Row[];
} | null>(null);

const num = (v: unknown) => (v === null || v === undefined || v === '' ? null : Number(v));
const str = (v: unknown) => (v === null || v === undefined ? '' : String(v));

const MODEL = 'Model forecast';
// shown only for a model governance approved and deployed (the API leaves the others out)
const MODEL_OK = 'Model forecast (approved)';
const ADDED_KEY = 'ff_forecast_added_metrics';
const COLORS: Record<string, string> = {
	Actual: 'var(--ff-series-1)',
	Plan: 'var(--ff-series-2)',
	Forecast: 'var(--ff-series-3)',
	[MODEL_OK]: 'var(--ff-series-4)',
	'Prior year': 'var(--ff-series-6)',
};

const pct = (v: number | null) =>
	v === null ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v * 100).toFixed(1)}%`;
const tone = (v: number | null) => (v === null ? '' : v >= 0 ? styles.good : styles.bad);

type Tab = 'metrics' | 'drivers' | 'accuracy' | 'lineage';
const TABS: [Tab, string][] = [
	['metrics', 'Metrics'],
	['drivers', 'Drivers'],
	['accuracy', 'Accuracy & back-test'],
	['lineage', 'Assumptions & lineage'],
];
// the month-by-month figures the Metrics tab lists, in this order
const MONTH_COLS = ['Actual', MODEL_OK, 'Forecast', 'Plan', 'Prior year'] as const;
const MONTH_HEAD: Record<string, string> = {
	Actual: 'Actual',
	[MODEL_OK]: 'Model (approved)',
	Forecast: 'Finance forecast',
	Plan: 'Plan',
	'Prior year': 'Prior year',
};

export function MetricExplorer({
	rows,
	f,
	focus,
	single = false,
}: {
	rows: Row[];
	f: Fmt;
	/** the metric to open on (a prediction's name) */
	focus?: string;
	/** the forecast detail pop-up: one metric, no list of metrics beside it */
	single?: boolean;
}) {
	const ctx = useContext(DashContext);
	// the drivers, their history, the back-test and the lineage come from the detail tile `explorer_detail` (the SQL of
	// one tile has a length limit); its columns are those of its first part, so each part is read back by meaning
	const detail = ctx?.tileRows?.('explorer_detail') ?? [];
	const metrics = rows.filter((r) => r.part === 'metric');
	const [picked, setPicked] = useState<string | null>(focus ?? null);
	const [tab, setTab] = useState<Tab>('metrics');
	const [cand, setCand] = useState<string | null>(null);
	// comparisons are switches: on shows the line, a second click takes it off again
	const [on, setOn] = useState<Record<string, boolean>>({
		Plan: true,
		'Prior year': false,
		Forecast: true,
		Band: false,
	});
	// metrics added from the organisation's registry (approved by the ontology administrator), kept per viewer
	const [added, setAdded] = useState<string[]>(() => {
		try {
			return JSON.parse(localStorage.getItem(ADDED_KEY) ?? '[]') as string[];
		} catch {
			return [];
		}
	});
	const keep = (ids: string[]) => {
		setAdded(ids);
		try {
			localStorage.setItem(ADDED_KEY, JSON.stringify(ids));
		} catch {
			/* kept for this visit only */
		}
	};
	if (!metrics.length) return <p className={styles.empty}>No forecast per metric yet.</p>;
	const regPicked = picked?.startsWith('reg:') ? picked.slice(4) : null;
	const m = metrics.find((r) => r.prediction === picked) ?? metrics[0]!;
	const name = str(m.prediction);
	const unit = str(m.unit);
	const mf: Fmt = unit === 'kboe/d' ? 'number1' : f;
	const of = (part: string) => rows.filter((r) => r.part === part && r.prediction === name);
	const ofD = (part: string) => detail.filter((r) => r.part === part && r.prediction === name);
	const drivers = ofD('driver').map((r) => ({
		...r,
		unit: r.series,
		latest: r.value,
		correlation: r.t,
		source: r.window,
	}));
	const lineage = ofD('lineage').map((r) => ({ field: r.driver, text: r.series, o: r.o }));
	const series = of('series').map((r) => (r.series === MODEL ? { ...r, series: MODEL_OK } : r));
	const has = (s: string) => series.some((r) => r.series === s);
	// a cost above plan or above last year is bad news
	const cost = name === 'Operating costs';
	const toneOf = (v: number | null) => tone(v === null ? null : cost ? -v : v);
	const months = [...new Set(series.map((r) => str(r.x)))].sort();
	const at = (x: string, s: string) =>
		num(series.find((r) => str(r.x) === x && r.series === s)?.value);
	const monthCols = MONTH_COLS.filter((c) => has(c));
	const shown = series.filter(
		(r) =>
			r.series === 'Actual' ||
			r.series === MODEL_OK ||
			(r.series === 'Forecast' && on.Forecast) ||
			((r.series === 'P10' || r.series === 'P90') && on.Band) ||
			(r.series === 'Plan' && on.Plan) ||
			(r.series === 'Prior year' && on['Prior year']),
	);
	const cmp =
		on.Plan && has('Plan') ? 'Plan' : on['Prior year'] && has('Prior year') ? 'Prior year' : '';
	const current = str(m.current_month);
	// the candidates: the promoted model first, then the best two others by accuracy
	const cands = of('candidate').sort(
		(a, b) =>
			Number(b.promoted === true) - Number(a.promoted === true) ||
			(num(b.accuracy) ?? 0) - (num(a.accuracy) ?? 0),
	);
	const promoted = cands.find((c) => c.promoted === true);
	const strip = cands.slice(0, 3);
	const selEngine = cand && cands.some((c) => c.engine === cand) ? cand : str(promoted?.engine);
	const toggle = (k: string) => setOn((o) => ({ ...o, [k]: !o[k] }));
	const chip = (k: string, label: string) =>
		k === 'Forecast' || k === 'Band' || has(k) ? (
			<button
				key={k}
				type="button"
				aria-pressed={!!on[k]}
				className={on[k] ? styles.mxChipOn : styles.mxChip}
				onClick={() => toggle(k)}
			>
				{label}
				{on[k] ? <span aria-hidden="true"> ✕</span> : null}
			</button>
		) : null;

	// the chart with its comparison switches; the tab bar; the chosen tab's body (on the dashboard below the chart, in
	// the forecast detail pop-up the tabs sit above it and Metrics shows the chart)
	const chartView = (
		<>
			<div className={styles.mxTabsRow}>
				<b className={styles.mxSub}>
					{name} · {unit}
				</b>
				<div className={styles.mxFilters} aria-label="Show">
					{chip('Plan', 'vs Plan')}
					{chip('Prior year', 'vs Prior year')}
					{has('Forecast') ? chip('Forecast', 'Finance forecast') : null}
					{has('P10') ? chip('Band', 'Likely range (80%)') : null}
				</div>
			</div>
			<div className={styles.mxPlot}>
				<LineChart
					legend={false}
					rows={shown}
					f={mf}
					dashed={['Plan', 'Forecast', MODEL_OK, 'Prior year']}
					order={['Actual', 'Forecast', MODEL_OK, 'Plan', 'Prior year']}
					colors={COLORS}
					band={{
						lo: 'P10',
						hi: 'P90',
						label: 'Likely range (80%)',
						color: COLORS[MODEL_OK],
					}}
					split={current}
					cmpSeries={cmp}
				/>
				<p className={styles.mxNote}>
					{selEngine && selEngine !== str(promoted?.engine)
						? `${engineName(selEngine)}: only the promoted model's forecast is stored, so the line shows ${engineName(str(promoted?.engine))}; its back-test is under Accuracy & back-test. `
						: ''}
					{current ? `Actuals to ${monthYear(current)}, the forecast after it` : ''} ·{' '}
					{unit}
					{cmp ? ` · bubble: actual vs ${cmp === 'Plan' ? 'plan' : 'prior year'}` : ''}
				</p>
			</div>
		</>
	);
	const tabBar = (
		<div className={styles.mxSeg} role="tablist" aria-label="Detail">
			{TABS.map(([k, label]) => (
				<button
					key={k}
					type="button"
					role="tab"
					aria-selected={tab === k}
					className={tab === k ? styles.mxSegOn : styles.mxSegBtn}
					onClick={() => setTab(k)}
				>
					{label}
				</button>
			))}
		</div>
	);
	const tabBody = (
		<>
			{tab === 'metrics' ? (
				<div className={styles.mxMonths}>
					<table className={styles.viTable}>
						<thead>
							<tr>
								<th>Month · {unit}</th>
								{monthCols.map((c) => (
									<th key={c}>{MONTH_HEAD[c]}</th>
								))}
								{has('Plan') ? <th>Actual or forecast vs plan</th> : null}
							</tr>
						</thead>
						<tbody>
							{months.map((x) => {
								const v = at(x, 'Actual') ?? at(x, MODEL_OK) ?? at(x, 'Forecast');
								const p = at(x, 'Plan');
								const d = v !== null && p ? v / p - 1 : null;
								return (
									<tr
										key={x}
										className={x === current ? styles.mxMonthNow : undefined}
									>
										<td>
											{monthYear(x)}
											{x === current
												? ' · now'
												: x > current
													? ' · forecast'
													: ''}
										</td>
										{monthCols.map((c) => (
											<td key={c}>{fmt(at(x, c), mf)}</td>
										))}
										{has('Plan') ? (
											<td className={toneOf(d)}>{pct(d)}</td>
										) : null}
									</tr>
								);
							})}
						</tbody>
					</table>
					<p className={styles.mxNote}>
						Six months of actuals, the current month and the months ahead (an approved
						model forecasts twelve). The model column is filled only for an approved
						model; finance&apos;s forecast is the latest estimate in force.
					</p>
				</div>
			) : tab === 'drivers' ? (
				<div className={styles.mxDrivers}>
					<div className={styles.mxSplitChart}>
						<div className={styles.mxQ}>
							<b>Which drivers move with {name}?</b>
							<span>
								The longer the bar, the more closely the driver rises and falls with{' '}
								{name}; to the right together, to the left opposite.
							</span>
						</div>
						<DriverAnalysis
							rows={[...ofD('corr'), ...of('sens')].map((r) => ({
								kind: r.part === 'corr' ? 'corr' : 'sens',
								window: r.window,
								o: r.o,
								driver: r.driver,
								lag: r.lag,
								value: r.value,
								n: r.n,
								t: r.t,
							}))}
							f={mf}
							metric={name}
							shapFor={name}
						/>
					</div>
					{/* only which drivers move with the metric (owner, 19 Nov 2026: "under drivers I only want to see
					    this"); the rescaled input lines and their latest values are gone from this tab */}
				</div>
			) : tab === 'accuracy' ? (
				<Accuracy back={ofD('backtest')} cands={cands} sel={selEngine} metric={name} />
			) : (
				<Lineage lin={lineage} drivers={drivers} model={str(m.model)} promoted={promoted} />
			)}
		</>
	);

	return (
		<div className={single ? `${styles.mx} ${styles.mxDetail}` : styles.mx}>
			<div className={styles.mxList} role="listbox" aria-label="Metric" hidden={single}>
				<div className={styles.mxHead} aria-hidden="true">
					<span>Metric</span>
					<span>{str(m.field) || 'Year'}</span>
					<span>vs plan</span>
					<span>vs prior year</span>
				</div>
				{metrics.map((r) => {
					const sel = r.prediction === name;
					const vp = num(r.vs_plan);
					const vy = num(r.vs_prior);
					return (
						<button
							key={str(r.prediction)}
							type="button"
							role="option"
							aria-selected={sel}
							className={sel ? styles.mxRowOn : styles.mxRow}
							onClick={() => {
								setPicked(str(r.prediction));
								setCand(null);
							}}
							title={`${str(r.field)}: ${str(r.source)}`}
						>
							<span className={styles.mxName}>
								{str(r.prediction)}
								<small>{str(r.unit)}</small>
							</span>
							<span className={styles.mxNum}>
								{fmt(num(r.forecast), r.unit === 'kboe/d' ? 'number1' : f)}
							</span>
							<span className={`${styles.mxNum} ${tone(vp)}`}>{pct(vp)}</span>
							<span className={`${styles.mxNum} ${tone(vy)}`}>{pct(vy)}</span>
						</button>
					);
				})}
				{added.map((id) => (
					<div key={id} className={styles.mxAddedRow}>
						<button
							type="button"
							role="option"
							aria-selected={regPicked === id}
							className={regPicked === id ? styles.mxRowOn : styles.mxRow}
							onClick={() => setPicked(`reg:${id}`)}
						>
							<span className={styles.mxName}>
								{id.replace(/_/g, ' ')}
								<small>registry</small>
							</span>
							<span className={styles.mxNum}>—</span>
							<span className={styles.mxNum}>—</span>
							<span className={styles.mxNum}>—</span>
						</button>
						<button
							type="button"
							className={styles.mxRemove}
							aria-label={`Remove ${id}`}
							onClick={() => {
								keep(added.filter((x) => x !== id));
								if (regPicked === id) setPicked(null);
							}}
						>
							✕
						</button>
					</div>
				))}
				<AddMetric
					shown={[...metrics.map((r) => str(r.prediction).toLowerCase()), ...added]}
					onAdd={(id) => {
						keep([...added, id]);
						setPicked(`reg:${id}`);
					}}
				/>
				<p className={styles.mxNote}>
					{str(m.field)}: the actual months plus the forecast for the rest of the year
					(finance&apos;s latest estimate; for production the approved model), against the
					full-year plan and the year before.
				</p>
			</div>

			{regPicked ? (
				<RegistryMetric id={regPicked} asof={str(m.current_month)} />
			) : (
				<>
					<section className={styles.mxMain} aria-label={`${name} by month`}>
						<div
							className={styles.mxCands}
							role="radiogroup"
							aria-label="Candidate models"
						>
							{strip.map((c) => {
								const isP = c.promoted === true;
								const sel = str(c.engine) === selEngine;
								return (
									<button
										key={str(c.engine)}
										type="button"
										role="radio"
										aria-checked={sel}
										className={sel ? styles.mxCandOn : styles.mxCand}
										onClick={() => setCand(str(c.engine))}
									>
										<span className={styles.mxCandHead}>
											<b title={engineName(str(c.engine))}>
												{isP ? (
													<i
														className={styles.mxDot}
														aria-hidden="true"
													/>
												) : null}
												{engineName(str(c.engine))}
											</b>
											{isP ? (
												<em>
													{m.model_approved === true
														? 'Approved'
														: 'Promoted'}
												</em>
											) : null}
										</span>
										<span className={styles.mxCandFigs}>
											<span>
												<small>Accuracy</small>
												{(num(c.accuracy) ?? 0).toFixed(2)}%
											</span>
											<span>
												<small title="RMSE: the root mean square error as a % of the actual">
													Typical error
												</small>
												{num(c.rmse) === null
													? '—'
													: `${num(c.rmse)!.toFixed(2)}%`}
											</span>
											<span>
												<small title="The actual months plus this model's forecast for the rest of the year">
													{str(m.field) || 'Year'}
												</small>
												{num(c.forecast) === null
													? '—'
													: fmt(num(c.forecast), mf)}
											</span>
											<span>
												<small>vs plan</small>
												<span className={tone(num(c.vs_plan))}>
													{pct(num(c.vs_plan))}
												</span>
											</span>
										</span>
									</button>
								);
							})}
						</div>
						{single ? (
							<dl className={styles.mxKpis}>
								<div>
									<dt title={str(m.source)}>{str(m.field) || 'Year'}</dt>
									<dd>{fmt(num(m.forecast), mf)}</dd>
									<small>
										{str(m.source) || 'no forecast for the open months'}
									</small>
								</div>
								<div>
									<dt>vs plan</dt>
									<dd className={toneOf(num(m.vs_plan))}>
										{pct(num(m.vs_plan))}
									</dd>
									<small>plan {fmt(num(m.plan), mf)}</small>
								</div>
								<div>
									<dt>vs prior year</dt>
									<dd className={toneOf(num(m.vs_prior))}>
										{pct(num(m.vs_prior))}
									</dd>
									<small>prior year {fmt(num(m.prior), mf)}</small>
								</div>
								<div>
									<dt>Back-test accuracy</dt>
									<dd>
										{num(promoted?.accuracy ?? m.accuracy) === null
											? '—'
											: `${num(promoted?.accuracy ?? m.accuracy)!.toFixed(2)}%`}
									</dd>
									<small>
										{engineName(str(promoted?.engine)) || 'no candidate run'}
									</small>
								</div>
								<div>
									<dt>Model status</dt>
									<dd>
										{m.model_approved === true
											? 'Approved'
											: 'Awaiting approval'}
									</dd>
									<small>
										{m.model_approved === true
											? 'its forecast is shown'
											: 'no model forecast until governance approves'}
									</small>
								</div>
							</dl>
						) : null}
						{single ? (
							<>
								{tabBar}
								{tab === 'metrics' ? (
									<>
										{chartView}
										{tabBody}
									</>
								) : (
									<div className={styles.mxDetailBody}>{tabBody}</div>
								)}
							</>
						) : (
							chartView
						)}
					</section>

					<Insight focus={name} />

					{/* below the chart, the metrics and the AI (owner, 19 Nov 2026): the metric's drivers, model health
					    and lineage across the block's full width; in the pop-up the tabs sit above the chart instead */}
					{single ? null : (
						<section className={styles.mxBelow} aria-label={`${name} details`}>
							{tabBar}
							<div className={styles.mxBelowBody}>{tabBody}</div>
						</section>
					)}
				</>
			)}
		</div>
	);
}

/** The rolling back-test: WAPE of every candidate at each origin (the selected candidate solid), beside the table. */
function Accuracy({
	back,
	cands,
	sel,
	metric,
}: {
	back: Row[];
	cands: Row[];
	sel: string;
	metric: string;
}) {
	if (!back.length) return <p className={styles.empty}>No back-test for this metric yet.</p>;
	const p = cands.find((c) => c.promoted === true);
	const best = cands.find((c) => c.promoted !== true);
	const pa = num(p?.accuracy);
	const ba = num(best?.accuracy);
	const rows: Row[] = back.map((b) => ({
		x: b.x,
		series: engineName(str(b.engine)),
		value: b.value,
	}));
	const selName = engineName(sel);
	const others = [...new Set(rows.map((r) => str(r.series)))].filter((n) => n !== selName);
	return (
		<div className={styles.mxHealth}>
			<p className={styles.mxVerdict}>
				<b>{pa === null ? '—' : `${pa.toFixed(1)}%`}</b> back-test accuracy of the promoted
				model for {metric}
				{p ? ` (${engineName(str(p.engine))}, ${str(p.n)} back-test months)` : ''}.{' '}
				{ba !== null && pa !== null ? (
					ba > pa ? (
						<span className={styles.mhWarn}>
							{engineName(str(best?.engine))} scored {(ba - pa).toFixed(2)} percentage
							points higher
						</span>
					) : (
						<span className={styles.mhOk}>Best fit of its run</span>
					)
				) : null}
			</p>
			<div className={styles.mxSplit}>
				<div className={styles.mxSplitChart}>
					<LineChart
						rows={rows}
						f="number2"
						dashed={others}
						order={[selName]}
						cmpSeries=""
					/>
					<p className={styles.mxNote}>
						Average % error at each back-test month (lower is better). Accuracy = 100 −
						that error over all back-test months.
					</p>
				</div>
				<table className={styles.mxTable}>
					<thead>
						<tr>
							<th>Model</th>
							<th>Accuracy</th>
							<th>Typical error</th>
						</tr>
					</thead>
					<tbody>
						{cands.map((c) => (
							<tr
								key={str(c.engine)}
								className={str(c.engine) === sel ? styles.mxTrOn : ''}
							>
								<td>
									{engineName(str(c.engine))}
									{c.promoted === true ? <small>promoted</small> : null}
								</td>
								<td>{(num(c.accuracy) ?? 0).toFixed(2)}%</td>
								<td>{(num(c.rmse) ?? 0).toFixed(2)}%</td>
							</tr>
						))}
					</tbody>
				</table>
			</div>
		</div>
	);
}

function Lineage({
	lin,
	drivers,
	model,
	promoted,
}: {
	lin: Row[];
	drivers: Row[];
	model: string;
	promoted: Row | undefined;
}) {
	const items: [string, string][] = [
		[
			'Model',
			promoted ? `${engineName(str(promoted.engine))} · ${model.split(' · ').pop()}` : model,
		],
		...lin
			.sort((a, b) => (num(a.o) ?? 0) - (num(b.o) ?? 0))
			.map((l) => [str(l.field), str(l.text)] as [string, string]),
		[
			'Drivers used',
			drivers.length
				? drivers.map((d) => str(d.driver)).join(', ')
				: 'none (its own history)',
		],
		[
			'Back-test',
			promoted
				? `${str(promoted.n)} back-test months, average error ${(num(promoted.wape) ?? 0).toFixed(2)}%`
				: '—',
		],
	];
	return (
		<dl className={styles.mxLineage}>
			{items.map(([k, v]) => (
				<div key={k}>
					<dt>{k}</dt>
					<dd>{v || '—'}</dd>
				</div>
			))}
			<p className={styles.mxNote}>
				Only the promoted model&apos;s forecast is stored; the other candidates carry their
				back-test. A model forecast is an engine output, not an approved outlook.
			</p>
		</dl>
	);
}

type Graded = { text: string; grounded: boolean };
type InsightOut = {
	headline: Graded;
	findings: (Graded & { title: string; severity: string })[];
	actions: (Graded & { owner: string })[];
	data_changed?: boolean;
};

/** AI Insights and the recommendation for one metric, on the screen (no pop-up): the tile's saved analysis of that
 *  metric's rows, written on first open and kept until the rows change. */
function Insight({ focus }: { focus: string }) {
	const ctx = useContext(DashContext);
	const [got, setGot] = useState<{ focus: string; out: InsightOut | null; err: string | null }>({
		focus: '',
		out: null,
		err: null,
	});
	const [refreshing, setRefreshing] = useState(false);
	const read = useCallback(
		(refresh: boolean) => {
			if (!ctx) return Promise.resolve();
			const q = new URLSearchParams({
				period: ctx.period,
				...Object.fromEntries(new URLSearchParams(ctx.filters)),
				lang: uiLang(),
				focus,
				...(refresh ? { refresh: 'true' } : {}),
			});
			return api<InsightOut>(
				`/api/packs/dashboards/${encodeURIComponent(ctx.dashId)}/tiles/explorer/insight?${q}`,
			).then(
				(out) => setGot({ focus, out, err: null }),
				(e: Error) => setGot({ focus, out: null, err: e.message }),
			);
		},
		[ctx, focus],
	);
	useEffect(() => {
		void read(false);
	}, [read]);
	const busy = refreshing || got.focus !== focus;
	const out = got.focus === focus ? got.out : null;
	const err = got.focus === focus ? got.err : null;
	return (
		<aside className={styles.mxAi} aria-label="AI Insights">
			<div className={styles.mxAiHead}>
				<h4>AI Insights</h4>
				<button
					type="button"
					className={styles.mxChip}
					disabled={busy}
					onClick={() => {
						setRefreshing(true);
						void read(true).finally(() => setRefreshing(false));
					}}
				>
					{busy ? 'Reading…' : 'Refresh'}
				</button>
			</div>
			{err ? (
				<p className={styles.mxNote}>The analysis could not be written: {err}</p>
			) : !out ? (
				<div className={styles.mxSkel} aria-busy="true">
					<p className={styles.mxNote}>Claude is reading {focus}…</p>
					{[92, 78, 85, 64].map((w) => (
						<span key={w} style={{ width: `${w}%` }} />
					))}
				</div>
			) : (
				<>
					<p className={styles.mxAiLead}>{out.headline.text}</p>
					<ul className={styles.mxAiList}>
						{out.findings.slice(0, 4).map((x, i) => (
							<li key={i}>
								<b>{x.title}</b> {x.text}
								{!x.grounded ? <small> · unchecked figure</small> : null}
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
			)}
		</aside>
	);
}

type RegMetric = {
	id: string;
	name: string;
	unit: string | null;
	in_force: boolean;
	status: string;
};

/** "+ Add metric": the organisation's registered metrics with an approved version in force (Admin → Data → Metrics,
 *  approved by the ontology's administrator) that are not in the block yet. A draft is never offered. */
function AddMetric({ shown, onAdd }: { shown: string[]; onAdd: (id: string) => void }) {
	const [open, setOpen] = useState(false);
	const [list, setList] = useState<RegMetric[] | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const show = () => {
		setOpen((o) => !o);
		if (list === null)
			api<{ metrics: RegMetric[] }>('/api/metrics').then(
				(d) => setList(d.metrics.filter((x) => x.in_force)),
				(e: Error) => setErr(plainError(e)),
			);
	};
	const free = (list ?? []).filter(
		(x) => !shown.includes(x.id) && !shown.includes(x.name.toLowerCase()),
	);
	return (
		<div className={styles.mxAdd}>
			<button type="button" className={styles.mxChip} aria-expanded={open} onClick={show}>
				+ Add metric
			</button>
			{open ? (
				<div className={styles.mxAddPop} role="dialog" aria-label="Add a metric">
					{err ? (
						<p className={styles.mxNote}>The registry could not be read: {err}</p>
					) : list === null ? (
						<p className={styles.mxNote}>Reading the approved metrics…</p>
					) : free.length ? (
						free.map((x) => (
							<button
								key={x.id}
								type="button"
								className={styles.mxAddItem}
								onClick={() => {
									onAdd(x.id);
									setOpen(false);
								}}
							>
								{x.name}
								<small>{x.unit ?? ''}</small>
							</button>
						))
					) : (
						<p className={styles.mxNote}>
							No approved metric to add yet. The ontology administrator approves
							metrics in Admin → Data → Metrics; an approved one appears here.
						</p>
					)}
				</div>
			) : null}
		</div>
	);
}

/** A metric added from the registry: its approved version month by month with the same months a year earlier. It
 *  has no forecast model of its own, so no candidates, drivers or AI analysis: the block says so. */
function RegistryMetric({ id, asof }: { id: string; asof: string }) {
	const [got, setGot] = useState<{
		id: string;
		out: { name: string; unit: string; version: number; rows: Row[] } | null;
		err: string | null;
	}>({ id: '', out: null, err: null });
	useEffect(() => {
		let live = true;
		const d = asof || new Date().toISOString().slice(0, 10);
		api<{ name: string; unit: string; version: number; rows: Row[] }>(
			`/api/metrics/${encodeURIComponent(id)}/monthly?asof=${d}`,
		).then(
			(out) => live && setGot({ id, out, err: null }),
			(e: Error) => live && setGot({ id, out: null, err: e.message }),
		);
		return () => {
			live = false;
		};
	}, [id, asof]);
	const out = got.id === id ? got.out : null;
	const err = got.id === id ? got.err : null;
	return (
		<section className={styles.mxReg} aria-label={`${id} by month`}>
			{err ? (
				<p className={styles.empty}>This metric could not be read: {err}</p>
			) : !out ? (
				<p className={styles.empty}>Reading {id}…</p>
			) : (
				<>
					<b className={styles.mxSub}>
						{out.name} · {out.unit} · registry version {out.version}
					</b>
					<div className={styles.mxPlot}>
						<LineChart
							rows={out.rows}
							f="number"
							dashed={['Prior year']}
							colors={COLORS}
							cmpSeries="Prior year"
						/>
					</div>
					<p className={styles.mxNote}>
						The approved metric month by month, against the same months a year earlier.
						It has no forecast model yet, so no candidates, drivers or AI analysis: the
						model team proposes one in Predictive Intelligence, and an administrator
						approves it.
					</p>
				</>
			)}
		</section>
	);
}
