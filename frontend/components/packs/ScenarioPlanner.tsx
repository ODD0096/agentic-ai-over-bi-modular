'use client';

/* Scenario Planning (owner, 19 Nov 2026: "the drivers change with the metric I plan; show the up and down scenario;
   the Scenario Planning tab must look exactly like this", after the photo of the earlier build): a what-if on a fiscal
   year. On top the metric, the segments and the regions. Left, the P&L variances: net revenue, operating costs, EBITDA
   and operating cash flow — the working forecast against the baseline, the prior forecast and the plan; the chosen
   metric opens into its chart (actuals, the working forecast, the baseline, and the band between the down and the up
   scenario) with the four figures under it. Right, the drivers of that metric: their positions on a radar, the named
   scenarios, top-line adjustments and a slider per driver with its effect. Every figure comes from
   /api/fpa-cockpit/planner (rows and stated arithmetic); a what-if is never written to a plan version. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '@/lib/predict/api';
import { Dialog } from '@/components/fpa/ui';
import { ModelChain } from '@/components/predict/ModelChain';
import { engineName, fmt, LineChart, type Row } from './charts';
import S from '../chatPage/suggest.module.css';
import styles from './packs.module.css';
import { plainError } from '@/lib/failText';

type Driver = {
	label: string;
	unit: string;
	latest: number | null;
	min: number;
	max: number;
	value: number | null;
	effect: number;
	how: string;
};
type Line = {
	line: string;
	unit: string;
	working: number;
	baseline: number;
	prior: number | null;
	plan: number | null;
	/** a figure of the year (Capex, Production volume), not a metric to plan */
	fixed?: boolean;
};
type Version = { id: string; name: string; status: string; year?: number } | null;
/** A saved scenario (an organisation's preset) run through the same formulas, side by side */
type Compared = {
	id: string;
	name: string;
	owner: string | null;
	status: string;
	metric: string;
	value: number;
	vs_baseline: number;
	free_cash_flow: number | null;
};
type Plan = {
	year: number;
	years: number[];
	last_month: string;
	versions: { baseline: Version; prior: Version; plan: Version };
	segments: string[];
	regions: { id: string; name: string }[];
	metrics: string[];
	presets: { id: string; name: string; description: string; changes: Record<string, number> }[];
	pass_through: { slope: number | null; r2: number | null; n: number };
	metric: string;
	drivers: Driver[];
	table: Line[];
	chart: Row[];
	figures: { working: number; baseline: number; best: number; worst: number };
	up_down: { best: Record<string, number>; worst: Record<string, number> };
	adjustments: Record<string, number>;
	model_check?: ModelCheckData;
	compare?: Compared[];
	/** income tax ÷ EBITDA of this year's closed months: the rate the cash flow is after */
	tax_rate?: number | null;
};
/** The Group EBITDA driver model beside the formulas (scenario.model_check in the API) */
type ModelCheckData = {
	available: boolean;
	why?: string;
	governed?: boolean;
	engine?: string;
	model_version_id?: number | null;
	model_version?: string | null;
	how?: string;
	months?: [string, string];
	n_months?: number;
	formula_change?: number;
	model_change?: number;
	change_gap?: number;
	formula_baseline?: number;
	model_baseline?: number;
	baseline_gap?: number;
	not_in_model?: string[];
	held?: string[];
	adjustments_not_in_model?: boolean;
};

const SEGMENT: Record<string, string> = {
	Upstream: 'Upstream',
	Downstream: 'Refining & Marketing',
	Midstream: 'Midstream & Corporate',
};
// a cost (or capital spend) above its comparison is bad news
const COST = (line: string) => line === 'Operating costs' || line === 'Capex';
/** One name per figure across the dashboards (screen audit, 20 Nov 2026): the planner's keys stay, the reader sees
 *  Opex (operating cost + G&A), the cash flow after tax and production as the year's average daily rate. */
const LABEL: Record<string, string> = {
	'Operating costs': 'Opex (operating cost + G&A)',
	'Operating cash flow': 'Operating cash flow, after tax',
	'Production volume': 'Upstream production, FY average',
};
const label = (line: string) => LABEL[line] ?? line;

/* the difference in % of the reference; the same figure reads "=" (review: "0.00%" on the baseline looked like a
   result) */
const pct = (a: number, b: number | null) =>
	b === null || !b
		? ''
		: Math.abs(a - b) < 0.005
			? '='
			: `${a - b > 0 ? '+' : a - b < 0 ? '−' : ''}${Math.abs(((a - b) / Math.abs(b)) * 100).toFixed(2)}%`;
const dp = (unit: string) => (unit === 'USD/MMBtu' ? 2 : unit === 'days' ? 0 : 1);

export function ScenarioPlanner() {
	const [moreOpen, setMoreOpen] = useState(false);
	const [year, setYear] = useState<number | null>(null);
	const [metric, setMetric] = useState('EBITDA');
	const [segments, setSegments] = useState<string[]>([]);
	const [regions, setRegions] = useState<string[]>([]);
	const [values, setValues] = useState<Record<string, number>>({});
	const [adjust, setAdjust] = useState<Record<string, number>>({});
	const [scenario, setScenario] = useState('Baseline');
	const [tab, setTab] = useState<'drivers' | 'chat'>('drivers');
	const [hidden, setHidden] = useState(false);
	const [editing, setEditing] = useState(false);
	const [data, setData] = useState<Plan | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

	useEffect(() => {
		let live = true;
		timer.current = setTimeout(
			() =>
				api<Plan>('/api/fpa-cockpit/planner', {
					method: 'POST',
					body: { year, metric, segments, regions, values, adjust },
				}).then(
					(d) => live && setData(d),
					(e: Error) => live && setErr(plainError(e)),
				),
			200,
		);
		return () => {
			live = false;
			if (timer.current) clearTimeout(timer.current);
		};
	}, [year, metric, segments, regions, values, adjust]);

	const chartRows = useMemo(
		() =>
			(data?.chart ?? []).map((r) =>
				r.series === 'Best case'
					? { ...r, series: 'P90' }
					: r.series === 'Worst case'
						? { ...r, series: 'P10' }
						: r,
			),
		[data],
	);

	if (err) return <p className={styles.empty}>Scenario Planning could not be read: {err}</p>;
	if (!data)
		return <p className={styles.empty}>Reading the year, the drivers and the scenarios…</p>;
	const yy = String(data.year).slice(2);
	// a next year's plan is the baseline itself: its column would read 0.00% on every line, so it is not drawn
	const planIsBaseline =
		!!data.versions.plan && data.versions.plan.id === data.versions.baseline?.id;
	const toggle = (list: string[], set: (v: string[]) => void, k: string) =>
		set(list.includes(k) ? list.filter((x) => x !== k) : [...list, k]);
	const scope = [
		segments.length ? segments.map((s) => SEGMENT[s] ?? s).join(', ') : 'all segments',
		regions.length
			? data.regions
					.filter((r) => regions.includes(r.id))
					.map((r) => r.name)
					.join(', ')
			: 'all regions',
	].join(' · ');
	const driverAt = (d: Driver) => values[d.label] ?? d.latest ?? d.min;
	const pick = (name: string, v: Record<string, number>) => {
		setScenario(name);
		setValues(v);
	};
	const presetValues = (changes: Record<string, number>) => {
		const all = Object.fromEntries(data.drivers.map((d) => [d.label, d]));
		const out: Record<string, number> = {};
		for (const [k, p] of Object.entries(changes)) {
			const d = all[k];
			const latest = d?.latest;
			if (d && latest != null)
				out[k] = Math.min(d.max, Math.max(d.min, latest * (1 + p / 100)));
		}
		return out;
	};

	return (
		<div className={styles.sp}>
			<div className={styles.spTop}>
				<div className={styles.spTitle}>
					<h3>
						What-if on FY
						<select
							aria-label="Fiscal year"
							value={data.year}
							onChange={(e) => setYear(Number(e.target.value))}
						>
							{data.years.map((y) => (
								<option key={y} value={y}>
									{y}
								</option>
							))}
						</select>
					</h3>
					<small>{scope} · USD m</small>
				</div>
				<div className={styles.spFilters}>
					<select
						className={styles.spMetric}
						aria-label="Metric"
						value={metric}
						onChange={(e) => setMetric(e.target.value)}
					>
						{data.metrics.map((m) => (
							<option key={m} value={m}>
								{label(m)}
							</option>
						))}
					</select>
					<span className={styles.spSep} aria-hidden="true" />
					<div className={styles.spChips} role="group" aria-label="Segments">
						{data.segments.map((s) => (
							<button
								key={s}
								type="button"
								aria-pressed={segments.includes(s)}
								className={segments.includes(s) ? styles.spChipOn : styles.spChip}
								onClick={() => toggle(segments, setSegments, s)}
							>
								{SEGMENT[s] ?? s}
							</button>
						))}
					</div>
					<div className={styles.spChips} role="group" aria-label="Regions">
						{data.regions.map((r) => (
							<button
								key={r.id}
								type="button"
								aria-pressed={regions.includes(r.id)}
								className={regions.includes(r.id) ? styles.spChipOn : styles.spChip}
								onClick={() => toggle(regions, setRegions, r.id)}
							>
								{r.name}
							</button>
						))}
					</div>
				</div>
			</div>

			<div className={hidden ? styles.spBodyFull : styles.spBody}>
				<section className={styles.spCard} aria-label="P&L variances">
					<div className={styles.spCardHead}>
						<b>P&amp;L variances</b>
						<span className={styles.spBadge}>
							{data.versions.baseline?.name ?? '—'}
						</span>
					</div>
					<table className={styles.spTable}>
						<thead>
							<tr>
								<th>Metric</th>
								<th>Working forecast</th>
								<th>vs. baseline</th>
								{/* each comparison by its version (screen audit, 20 Nov 2026): a next year's plan against
								    this year's forecast, year against year */}
								<th title={data.versions.prior?.name ?? undefined}>
									vs.{' '}
									{data.versions.prior
										? `${data.versions.prior.id}${data.versions.prior.year && data.versions.prior.year !== data.year ? ` (FY${String(data.versions.prior.year).slice(2)})` : ''}`
										: 'prior forecast'}
								</th>
								{planIsBaseline ? null : (
									<th title={data.versions.plan?.name ?? undefined}>
										vs. {data.versions.plan?.name ?? 'plan'}
									</th>
								)}
							</tr>
						</thead>
						<tbody>
							{data.table.map((l) => {
								const on = l.line === data.metric;
								const tone = (b: number | null) =>
									b === null || Math.abs(l.working - b) < 0.5
										? ''
										: (COST(l.line) ? l.working < b : l.working > b)
											? styles.good
											: styles.bad;
								const cell = (b: number | null) => (
									<td>
										{b === null
											? '—'
											: fmt(
													b,
													l.unit === 'kboe/d' ? 'number1' : 'number',
												)}{' '}
										<small className={tone(b)}>{pct(l.working, b)}</small>
									</td>
								);
								return [
									<tr
										key={l.line}
										className={
											l.fixed
												? `${styles.spRow} ${styles.spRowFixed}`
												: on
													? styles.spRowOn
													: styles.spRow
										}
										// Capex and Production volume are figures of the year, not metrics to plan
										onClick={l.fixed ? undefined : () => setMetric(l.line)}
										aria-selected={l.fixed ? undefined : on}
									>
										<th scope="row">
											<span aria-hidden="true">
												{l.fixed ? '·' : on ? '▾' : '▸'}
											</span>{' '}
											{label(l.line)} <small>({l.unit})</small>
										</th>
										<td className={styles.spWork}>
											{fmt(
												l.working,
												l.unit === 'kboe/d' ? 'number1' : 'number',
											)}
										</td>
										{cell(l.baseline)}
										{cell(l.prior)}
										{planIsBaseline ? null : cell(l.plan)}
									</tr>,
									on ? (
										<tr key={`${l.line}-chart`} className={styles.spChartRow}>
											<td colSpan={planIsBaseline ? 4 : 5}>
												<div className={styles.spChart}>
													<LineChart
														rows={chartRows}
														f="number"
														dashed={['Baseline']}
														order={[
															'Actual',
															'Working forecast',
															'Baseline',
														]}
														colors={{
															Actual: 'var(--ff-series-1)',
															'Working forecast':
																'var(--ff-series-2)',
															Baseline: 'var(--ff-series-6)',
														}}
														band={{
															lo: 'P10',
															hi: 'P90',
															label: 'Range between the cases',
															color: 'var(--ff-series-1)',
															opacity: 0.1,
															edges: {
																hi: 'Best case',
																lo: 'Worst case',
																hiColor: 'var(--ff-ok-text)',
																loColor: 'var(--ff-bad-text)',
															},
														}}
														split={data.last_month}
														cmpSeries=""
													/>
												</div>
												<div className={styles.spFigures}>
													{(
														[
															[
																`Working FY${yy}`,
																data.figures.working,
															],
															['Best case', data.figures.best],
															['Baseline', data.figures.baseline],
															['Worst case', data.figures.worst],
														] as const
													).map(([k, v]) => (
														<div key={k}>
															<small>{k}</small>
															<b>{fmt(v, 'number')}</b>
														</div>
													))}
												</div>
											</td>
										</tr>
									) : null,
								];
							})}
						</tbody>
					</table>
					<p className={styles.mxNote}>
						Baseline: {data.versions.baseline?.name ?? '—'}
						{data.versions.baseline?.status === 'draft' ? ' (draft)' : ''}
						{planIsBaseline ? ', which is also the plan' : ''}; compared with:{' '}
						{data.versions.prior
							? `${data.versions.prior.name} (${data.versions.prior.status})${data.versions.prior.year && data.versions.prior.year !== data.year ? `, the fiscal year ${data.versions.prior.year}, year against year` : ''}`
							: 'no earlier forecast of this year'}
						{planIsBaseline ? '' : `; plan: ${data.versions.plan?.name ?? '—'}`}. Best
						and worst case: every driver of {data.metric} at the good or bad end of its
						own year-on-year moves (P90 / P10 of the last two years). Operating cash
						flow: EBITDA − the change in working capital − income tax at this
						year&apos;s rate to date
						{data.tax_rate != null
							? ` (${(data.tax_rate * 100).toFixed(1)}% of EBITDA)`
							: ''}
						, as the Executive Overview&apos;s statements show it. Production volume: the fields&apos;
						actual months, then their plan, moved by the Upstream production driver; the
						year&apos;s average. Capex: actual, then the latest estimate or the budget,
						by segment (not by region); no driver moves it. Free cash flow = operating
						cash flow − capex; net debt is not shown, as no borrowing is loaded.
					</p>
					{data.compare?.length ? (
						<div className={styles.spCompare} aria-label="Saved scenarios compared">
							<b>Saved scenarios compared</b>
							<table className={styles.spTable}>
								<thead>
									<tr>
										<th>Scenario</th>
										<th>Owner</th>
										<th>
											{data.metric} FY{String(data.year).slice(2)}
										</th>
										<th>vs. baseline</th>
										<th>Free cash flow</th>
										<th>Status</th>
									</tr>
								</thead>
								<tbody>
									{data.compare.map((c) => (
										<tr key={c.id} className={styles.spRowFixed}>
											<th scope="row">{c.name}</th>
											<td>{c.owner ?? '—'}</td>
											<td>{fmt(c.value, 'number')}</td>
											<td
												className={
													Math.abs(c.vs_baseline) < 0.5
														? ''
														: (
																	COST(c.metric)
																		? c.vs_baseline < 0
																		: c.vs_baseline > 0
															  )
															? styles.good
															: styles.bad
												}
											>
												{signed(c.vs_baseline)}
											</td>
											<td>
												{c.free_cash_flow === null
													? '—'
													: fmt(c.free_cash_flow, 'number')}
											</td>
											<td>{c.status}</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					) : null}
				</section>

				{hidden ? (
					<button
						type="button"
						className={styles.spShow}
						onClick={() => setHidden(false)}
					>
						Show drivers
					</button>
				) : (
					<aside className={styles.spPanel} aria-label="What-if drivers">
						<div className={styles.spPanelHead}>
							<button
								type="button"
								className={styles.spLink}
								onClick={() => setHidden(true)}
							>
								Hide
							</button>
							<small>What-if · never changes official versions</small>
						</div>
						<div className={styles.spTabs} role="tablist" aria-label="Panel">
							{(
								[
									['drivers', 'Drivers'],
									['chat', 'Scenario chat'],
								] as const
							).map(([k, l]) => (
								<button
									key={k}
									type="button"
									role="tab"
									aria-selected={tab === k}
									className={tab === k ? styles.spTabOn : styles.spTab}
									onClick={() => setTab(k)}
								>
									{l}
								</button>
							))}
						</div>
						{tab === 'drivers' ? (
							<>
								<div className={styles.spTopRow}>
								<DriverRadar drivers={data.drivers} values={values} />
								<div
									className={styles.spScenarios}
									role="radiogroup"
									aria-label="Scenario"
								>
									{(() => {
										// the first three scenarios show; the rest open liquid-style under More (owner,
										// 22 Nov 2026), the chosen one always in view
										const all = [
											{ name: 'Baseline', v: {} as Record<string, number> },
											...data.presets.map((p) => ({
												name: p.name,
												v: presetValues(p.changes),
											})),
											{ name: 'Worst case', v: data.up_down.worst },
											{ name: 'Best case', v: data.up_down.best },
										];
										const chip = (s: (typeof all)[number]) => (
											<button
												key={s.name}
												type="button"
												role="radio"
												aria-checked={scenario === s.name}
												className={scenario === s.name ? styles.spChipOn : styles.spChip}
												onClick={() => pick(s.name, s.v)}
											>
												{s.name}
											</button>
										);
										const head = all.slice(0, 3);
										const rest = all.slice(3);
										const chosenHidden = !moreOpen && rest.some((s) => s.name === scenario);
										return (
											<>
												{head.map(chip)}
												{chosenHidden && chip(rest.find((s) => s.name === scenario)!)}
												{rest.length > 0 && (
													<button
														type="button"
														className={styles.spMore}
														aria-expanded={moreOpen}
														onClick={() => setMoreOpen((o) => !o)}
													>
														{moreOpen ? 'Less' : `More · ${rest.length}`}
													</button>
												)}
												<div className={styles.spRest} data-open={moreOpen || undefined}>
													<div>{rest.filter((s) => !(chosenHidden && s.name === scenario)).map(chip)}</div>
												</div>
											</>
										);
									})()}
								</div>
								</div>
								<div className={styles.spBlockHead}>
									<b>Top-line adjustments</b>
									<button
										type="button"
										className={styles.spLink}
										onClick={() => setEditing((e) => !e)}
									>
										{editing ? 'Done' : 'Edit'}
									</button>
								</div>
								{editing ? (
									<div className={styles.spAdjust}>
										{['Net revenue', 'Operating costs'].map((k) => (
											<label key={k}>
												{k}, USD m for the year
												<input
													type="number"
													step={10}
													value={adjust[k] ?? 0}
													onChange={(e) =>
														setAdjust((a) => ({
															...a,
															[k]: Number(e.target.value) || 0,
														}))
													}
												/>
											</label>
										))}
									</div>
								) : (
									<small className={styles.spMuted}>
										{Object.keys(data.adjustments).length
											? Object.entries(data.adjustments)
													.map(
														([k, v]) =>
															`${k} ${v > 0 ? '+' : '−'}${fmt(Math.abs(v), 'number')}`,
													)
													.join(' · ')
											: 'None applied'}
									</small>
								)}
								<div className={styles.spBlockHead}>
									<b>Drivers</b>
									<button
										type="button"
										className={styles.spLink}
										onClick={() => pick('Baseline', {})}
									>
										Reset
									</button>
								</div>
								<div className={styles.spDrivers}>
									{data.drivers.map((d) => {
										const v = driverAt(d);
										const pos = (v - d.min) / (d.max - d.min || 1);
										return (
											<label
												key={d.label}
												className={styles.spDriver}
												title={d.how}
											>
												<span className={styles.spDriverTop}>
													<b>
														{d.label} <small>({d.unit})</small>
													</b>
													<span
														className={
															Math.abs(d.effect) < 0.5
																? styles.spMuted
																: d.effect > 0 ===
																	  !COST(data.metric)
																	? styles.good
																	: styles.bad
														}
													>
														{d.effect > 0
															? '+'
															: d.effect < 0
																? '−'
																: ''}
														{fmt(Math.abs(d.effect), 'number')}{' '}
														{data.metric === 'EBITDA' ? 'EBITDA' : ''}
													</span>
													<span className={styles.spVal}>
														{v.toFixed(dp(d.unit))}
														<small>{d.unit}</small>
													</span>
												</span>
												<span className={styles.spSlider}>
													<input
														type="range"
														min={d.min}
														max={d.max}
														step={(d.max - d.min) / 200}
														value={v}
														aria-label={`${d.label}, ${d.unit}`}
														onChange={(e) => {
															setScenario('Custom');
															setValues((x) => ({
																...x,
																[d.label]: Number(e.target.value),
															}));
														}}
													/>
													{/* the design system's ThresholdSlider (owner's reference, 19 Nov 2026): a
													    recessed track with fine ticks, the baseline as an ink mark, a glass handle
													    with a glowing yellow bar; the native range on top keeps drag and keys */}
													{Array.from({ length: 41 }, (_, k) => (
														<em
															key={k}
															className={k % 5 ? styles.spTick : styles.spTickLong}
															style={{ left: `calc(${k * 2.5}% * 0.94 + 3%)` }}
														/>
													))}
													{d.latest != null && (
														<b
															className={styles.spBase}
															style={{
																left: `calc(${((d.latest - d.min) / (d.max - d.min || 1)) * 100}% * 0.94 + 3%)`,
															}}
														/>
													)}
													<i
														className={styles.spHandle}
														style={{ left: `calc(${pos * 100}% * 0.94 + 3%)` }}
													/>
												</span>
												<span className={styles.spScale} aria-hidden="true">
													<small>{d.min.toFixed(dp(d.unit))}</small>
													{d.latest != null && (
														<small
															style={{
																left: `calc(${((d.latest - d.min) / (d.max - d.min || 1)) * 100}% * 0.94 + 3%)`,
															}}
														>
															baseline {d.latest.toFixed(dp(d.unit))}
														</small>
													)}
													<small>{d.max.toFixed(dp(d.unit))}</small>
												</span>
											</label>
										);
									})}
								</div>
								{data.model_check && <ModelCheck c={data.model_check} />}
							</>
						) : (
							<PlannerChat
								data={data}
								state={{
									year: data.year,
									metric,
									segments,
									regions,
									values,
									adjust,
								}}
							/>
						)}
					</aside>
				)}
			</div>
		</div>
	);
}

const signed = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${fmt(Math.abs(v), 'number')}`;
const mon = (iso: string) =>
	new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', {
		month: 'short',
		year: 'numeric',
	});

/** The driver model beside the formulas (owner, 20 Nov 2026: "model as a check"): the change the same driver moves
 *  give over the same months, and the two baselines; the model's lineage opens in the middle. */
function ModelCheck({ c }: { c: ModelCheckData }) {
	const [lineage, setLineage] = useState(false);
	const rows: [string, number, number, number][] = c.available
		? [
				['Change from the drivers', c.formula_change!, c.model_change!, c.change_gap!],
				['Baseline', c.formula_baseline!, c.model_baseline!, c.baseline_gap!],
			]
		: [];
	const notes = [
		c.not_in_model?.length ? `not in the model: ${c.not_in_model.join(', ')}` : '',
		c.held?.length ? `held at their last value: ${c.held.join(', ')}` : '',
		c.adjustments_not_in_model ? 'top-line adjustments are not in the model' : '',
	].filter(Boolean);
	return (
		<section aria-label="Model check" title={c.how}>
			<div className={styles.spBlockHead}>
				<b>Model check</b>
				{c.model_version_id ? (
					<button
						type="button"
						className={styles.spLink}
						onClick={() => setLineage(true)}
					>
						Lineage
					</button>
				) : null}
			</div>
			<small className={styles.spMuted}>
				{c.governed
					? `Approved ${engineName(c.engine)} model ${c.model_version ?? ''}`
					: 'No approved model'}
				{c.available && c.months
					? ` · Group EBITDA, ${mon(c.months[0])} – ${mon(c.months[1])} (${c.n_months} months), USD m`
					: ''}
			</small>
			{c.available ? (
				<table className="mt-1.5 w-full text-[12px] tabular-nums">
					<thead>
						<tr className="text-left text-[var(--ff-fg-muted)]">
							<th className="py-1 font-medium" />
							<th className="py-1 text-right font-medium">Formulas</th>
							<th className="py-1 text-right font-medium">Model</th>
							<th className="py-1 text-right font-medium">Gap</th>
						</tr>
					</thead>
					<tbody>
						{rows.map(([label, f, m, g]) => (
							<tr key={label} className="border-t border-[var(--ff-border-subtle)]">
								<td className="py-1">{label}</td>
								<td className="py-1 text-right">
									{label === 'Baseline' ? fmt(f, 'number') : signed(f)}
								</td>
								<td className="py-1 text-right">
									{label === 'Baseline' ? fmt(m, 'number') : signed(m)}
								</td>
								<td className="py-1 text-right">{signed(g)}</td>
							</tr>
						))}
					</tbody>
				</table>
			) : (
				<small className={styles.spMuted}> · {c.why}</small>
			)}
			{notes.length ? <small className={styles.spMuted}>{notes.join(' · ')}.</small> : null}
			{lineage && c.model_version_id ? (
				<Dialog
					side
					title="Lineage of the driver model"
					sub="From the source tables to the check beside the planner"
					onClose={() => setLineage(false)}
				>
					<ModelChain modelId={c.model_version_id} />
				</Dialog>
			) : null}
		</section>
	);
}

/** Where each driver of the metric stands between its low and its high: the what-if (filled) against the latest
 *  values (dashed). */
function DriverRadar({ drivers, values }: { drivers: Driver[]; values: Record<string, number> }) {
	const n = drivers.length;
	if (n < 3) return null;
	const R = 64;
	const c = 92;
	const pt = (i: number, r: number) => {
		const a = (Math.PI * 2 * i) / n - Math.PI / 2;
		return [c + Math.cos(a) * r, c + Math.sin(a) * r];
	};
	const poly = (get: (d: Driver) => number | null) =>
		drivers
			.map((d, i) => {
				const v = get(d) ?? d.min;
				const p = Math.max(0.05, Math.min(1, (v - d.min) / (d.max - d.min || 1)));
				return pt(i, R * p)
					.map((x) => x.toFixed(1))
					.join(',');
			})
			.join(' ');
	return (
		<svg
			viewBox="-24 -6 232 196"
			className={styles.spRadar}
			role="img"
			aria-label="Drivers between their low and high"
		>
			{[0.25, 0.5, 0.75, 1].map((k) => (
				<polygon
					key={k}
					points={drivers.map((_, i) => pt(i, R * k).join(',')).join(' ')}
					fill="none"
					stroke="var(--ff-chart-grid)"
				/>
			))}
			<polygon
				points={poly((d) => d.latest)}
				fill="none"
				stroke="var(--ff-title)"
				strokeDasharray="3 3"
			/>
			<polygon
				points={poly((d) => values[d.label] ?? d.latest)}
				fill="var(--ff-accent, #f2dc3b)"
				fillOpacity="0.75"
				stroke="var(--ff-accent, #f2dc3b)"
			/>
			{drivers.map((d, i) => {
				const [x, y] = pt(i, R + 14);
				return (
					<text
						key={d.label}
						x={x}
						y={y}
						fontSize="7.5"
						textAnchor="middle"
						fill="var(--ff-chart-label)"
					>
						{d.label}
					</text>
				);
			})}
		</svg>
	);
}

/** The scenario chat (owner, 19 Nov 2026: "link it directly with the scenario agent"): questions about the what-if on
 *  the screen go to the scenario agent (fpa_cockpit.scenario_agent, read and propose only); each answer carries the
 *  planner's own card — the metric against the baseline and each driver's effect — beside the agent's words, whose
 *  figures are checked against the what-if. Chips apply a scenario or ask a common question. */
type ChatTurn = {
	question: string;
	answer?: string;
	ungrounded?: string[];
	err?: string;
	card?: {
		metric: string;
		year: number;
		working: number;
		baseline: number;
		basis: string;
		drivers: { label: string; value: number; unit: string; effect: number }[];
	};
};

function PlannerChat({ data, state }: { data: Plan; state: Record<string, unknown> }) {
	const [turns, setTurns] = useState<ChatTurn[]>([]);
	const [q, setQ] = useState('');
	const [busy, setBusy] = useState(false);
	const end = useRef<HTMLDivElement | null>(null);
	useEffect(() => {
		end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' });
	}, [turns]);
	const ask = (question: string) => {
		const text = question.trim();
		if (!text || busy) return;
		setBusy(true);
		setQ('');
		setTurns((t) => [...t, { question: text }]);
		api<ChatTurn>('/api/fpa-cockpit/planner/chat', {
			method: 'POST',
			body: { state, question: text },
		})
			.then(
				(r) => setTurns((t) => [...t.slice(0, -1), r]),
				(e: Error) =>
					setTurns((t) => [...t.slice(0, -1), { question: text, err: e.message }]),
			)
			.finally(() => setBusy(false));
	};
	const sgn = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${fmt(Math.abs(v), 'number')}`;
	return (
		<div className={styles.spChat}>
			<div className={styles.spChatLog} aria-live="polite">
				{turns.length === 0 ? (
					<p className={styles.spMuted}>
						Ask the scenario agent about this what-if: {data.metric}, FY{data.year},
						working {fmt(data.figures.working, 'number')} against a baseline of{' '}
						{fmt(data.figures.baseline, 'number')}.
					</p>
				) : null}
				{turns.map((t, i) => (
					<div key={i} className={styles.spTurn}>
						<p className={styles.spAsk}>{t.question}</p>
						{t.err ? (
							<p className={styles.spMuted}>
								The scenario agent could not answer: {t.err}
							</p>
						) : !t.answer ? (
							<p className={styles.spMuted}>
								The scenario agent is reading the what-if…
							</p>
						) : (
							<div className={styles.spReply}>
								<i className={styles.spDot} aria-hidden="true" />
								<div>
									{t.card ? (
										<div className={styles.spCard}>
											<b>
												{t.card.metric} {fmt(t.card.working, 'number')} vs
												baseline {fmt(t.card.baseline, 'number')} (
												{sgn(t.card.working - t.card.baseline)})
											</b>
											<small>{t.card.basis}</small>
											<table>
												<tbody>
													{t.card.drivers.map((d) => (
														<tr key={d.label}>
															<td>
																{d.label} ·{' '}
																{fmt(d.value, 'number1')}{' '}
																<small>{d.unit}</small>
															</td>
															<td
																className={
																	d.effect >= 0
																		? styles.good
																		: styles.bad
																}
															>
																{sgn(d.effect)}
															</td>
														</tr>
													))}
												</tbody>
											</table>
										</div>
									) : null}
									<p className={styles.spAnswer}>{t.answer}</p>
									{t.ungrounded?.length ? (
										<small className={styles.bad}>
											Not in the data: {t.ungrounded.join(', ')}
										</small>
									) : null}
									<small className={styles.spMuted}>
										Scenario agent · proposes only, a person decides
									</small>
								</div>
							</div>
						)}
					</div>
				))}
				<div ref={end} />
			</div>
			{/* two example questions, as the Chief of Staff shows them (owner, 19 Nov 2026: "too many prompts, at most
			    two examples"); the scenarios stay in the Drivers tab; an example already asked gives way to the next */}
			<div className={styles.spSuggest} role="group" aria-label="Try asking">
				<span aria-hidden="true">↳</span>
				{[
					`Explain ${data.metric} against the baseline`,
					'Which driver matters most?',
					'What happens in the worst case?',
				]
					.filter((x) => !turns.some((t) => t.question === x))
					.slice(0, 2)
					.map((x) => (
						<button
							key={x}
							type="button"
							className={`ff-chip ff-chip-sm ${S.glass}`}
							disabled={busy}
							onClick={() => ask(x)}
						>
							{x}
						</button>
					))}
			</div>
			<form
				className={styles.spChatForm}
				onSubmit={(e) => {
					e.preventDefault();
					ask(q);
				}}
			>
				<input
					value={q}
					onChange={(e) => setQ(e.target.value)}
					placeholder="Ask a what-if question"
					aria-label="Ask the scenario agent"
					maxLength={500}
				/>
				<button type="submit" disabled={busy || q.trim().length < 2}>
					{busy ? '…' : 'Ask'}
				</button>
			</form>
		</div>
	);
}
