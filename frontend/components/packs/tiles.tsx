'use client';

/* A pack tile and what it needs to be drawn: shared by the curated dashboards and the dashboards people make
   themselves. Every figure is a row of the tile's query; the tile names its source tables and links to the chat. */

import { DotOrText } from '@/components/home/DotNumber';
import { useContext, useState, type CSSProperties, type ReactNode } from 'react';
import Link from 'next/link';
import { MetricExplorer } from './MetricExplorer';
import { ScenarioBridge } from './ScenarioBridge';
import { ScenarioPlanner } from './ScenarioPlanner';
import { InfoTip } from './InfoTip';
import { ForecastTable } from './ForecastTable';
import { SmallMultiples } from './SmallMultiples';
import { BurnDown, ContingencyPool, ProjectProgress } from './BudgetControl';
import { VarianceInvestigation } from './VarianceInvestigation';
import {
	ForecastWidget,
	type Kind as ForecastKind,
	type WidgetData,
} from '@/components/predict/ForecastWidget';
import {
	Balance,
	Bars,
	Columns,
	Exposures,
	Change,
	Donut,
	Events,
	Heatmap,
	LineChart,
	PairBars,
	Pareto,
	Radar,
	Stacked,
	Table,
	Waterfall,
	fmt,
	fmtDate,
	type Fmt,
	type Row,
	Statements,
	OpenDetail,
	VarianceTree,
	WaterfallColumns,
	Sankey,
	BoxPlot,
	Bullet,
	Dumbbell,
	DotWaterfall,
	PeerSlope,
	PairedBars,
	CycleTimeline,
	Commentary,
	DriverAnalysis,
	ModelHealth,
	ExceptionList,
	ChartToggle,
	TargetDots,
	ParetoDots,
} from './charts';
import type { WidgetResult } from '@/types/widgets';
import { OpenUITile } from './OpenUITile';
import dynamic from 'next/dynamic';
import styles from './packs.module.css';
import { failText } from '@/lib/failText';

const ScenarioPanel = dynamic(() =>
	import('@/features/budgeting-fpa/components/cockpit/ScenarioPanel').then(
		(module) => module.ScenarioPanel,
	),
);

export type Option = { value: string; label: string };
export type Catalog = {
	asof: string;
	periods: Option[];
	/** the period a dashboard opens with (the organisation's own, e.g. QTD for a bank) */
	default_period: string;
	filters: { id: string; label: string; all_label: string; options: Option[] }[];
	dashboards: {
		id: string;
		title: string;
		question?: string;
		module?: string | null;
		/** runs on its own fixed period (its one period shown, not chosen) */
		fixed_period?: boolean;
		/** the catalog's filters this dashboard's figures use; absent: all of them */
		filter_ids?: string[];
		/** the dashboard's own periods (a module's dashboards); else the catalog's */
		periods?: Option[];
		/** the period this dashboard opens with, when it has its own periods */
		default_period?: string;
		/** a module's own page layout (``cockpit``: the FP&A cockpit, frontend/components/fpaCockpit/) */
		layout?: string | null;
		subtitle?: string | null;
	}[];
	/** the organisation's reporting currency (money is shown with its symbol) */
	currency?: { code: string; symbol: string };
	/** the business-function modules the organisation uses */
	modules?: { id: string; title: string; functions: string[]; description: string }[];
};
export type Tile = {
	id: string;
	type:
		| 'kpis'
		| 'line'
		| 'bars'
		| 'stacked'
		| 'waterfall'
		| 'heatmap'
		| 'pareto'
		| 'balance'
		| 'events'
		| 'table'
		| 'forecast'
		| 'donut'
		| 'pairbars'
		| 'radar'
		| 'columns'
		| 'exposures'
		/** a module's interactive tile that reads its own API (FP&A cockpit Scenario Planning) */
		| 'scenario'
		/** the three statements side by side (Statements in charts.tsx) */
		| 'statements'
		| 'tree'
		| 'waterfall_cols'
		| 'sankey'
		| 'boxplot'
		| 'bullet'
		| 'dumbbell'
		| 'paired_bars'
		| 'cycle_timeline'
		| 'small_multiples'
		| 'commentary'
		| 'driver_analysis'
		/** metrics as rows, the clicked one's chart beside them (MetricExplorer.tsx) */
		| 'metric_explorer'
		/** the promoted model's accuracy per metric (ModelHealth in charts.tsx) */
		| 'model_health'
		/** Scenario Planning's driver bridge (ScenarioBridge.tsx) */
		| 'scenario_bridge'
		/** Scenario Planning's planner: a fiscal year per metric, scope and driver (ScenarioPlanner.tsx) */
		| 'scenario_planner'
		/** Forecasts by metric (ForecastTable.tsx); a row opens the forecast detail */
		| 'forecast_table'
		/** D2's variance investigation: price, volume, lifting cost by field (VarianceInvestigation.tsx) */
		| 'variance_investigation'
		/** Budget Control (BudgetControl.tsx): the burn-down, project cost vs progress, the contingency pool */
		| 'burn_down'
		| 'project_progress'
		| 'contingency_pool'
		/** findings that need a person, sorted by risk (ExceptionList in charts.tsx) */
		| 'exceptions';
	title?: string;
	/** a sentence under the tile's body: what its figures mean */
	note?: string;
	/** a table: a total row summing its numeric columns */
	total?: boolean;
	subtitle?: string;
	span?: number;
	/** on a dashboard with a fit grid: the row (from 1) and the number of the 12 columns the tile takes */
	row?: number;
	cols?: number;
	/** a KPI row: the detail tile each KPI opens; a statements tile: the detail tile it opens */
	opens?: Record<string, string> | string;
	/** a variance tree: the comparisons it switches between */
	compare?: { key: string; label: string }[];
	/** a variance tree: how many of its metrics show as switches (the rest are added) */
	metrics_shown?: number;
	format?: Fmt;
	x_type?: 'month' | 'day';
	better?: string;
	sort?: string;
	dashed?: string[];
	/** a table that shows every row on the fit grid (a statement) */
	all_rows?: boolean;
	/** a line chart whose value axis starts at zero (no truncated axis) */
	zero_axis?: boolean;
	order?: string[];
	/** pair bars: the names of the two parts (a, b) */
	series?: string[];
	/** donut: a short line under the total, and a sentence under the legend */
	center_label?: string;
	caption?: string;
	ask?: string;
	columns?: {
		key: string;
		label: string;
		format?: Fmt;
		unit?: string;
		pill?: boolean;
		wrap?: boolean;
		wide?: boolean;
	}[];
	target_metric?: string;
	metrics?: string[];
	sources: string[];
	/** each source table with a readable name; the raw table name stays in a tooltip */
	source_labels?: SourceLabel[];
	rows: Row[];
	error?: string;
	/** on a person's own dashboard: where the tile comes from */
	key?: string;
	source?: 'pack' | 'ai' | 'forecast' | 'openui' | 'chat' | 'widget';
	/** a tile placed from the Widget Library: its placement, instance and the result's status and provenance */
	placement_id?: string;
	instance_id?: string;
	logical_id?: string;
	widget?: Omit<WidgetResult, 'rows' | 'render'>;
	/** on a person's own dashboard: the tile's place on the 12-column grid */
	layout?: { x: number; y: number; w: number; h: number };
	/** a tile pinned from chat: re-read now (live) or the rows read when it was pinned (snapshot_at) */
	live?: boolean;
	snapshot_at?: string | null;
	pinned_at?: string | null;
	from_title?: string | null;
	question?: string;
	/** an AI-made tile states the query its figures come from */
	sql?: string;
	/** a forecast tile: the widget kind and the latest approved forecast (null when none is approved any more) */
	kind?: string;
	spec_id?: number;
	horizon?: number | null;
	forecast?: WidgetData | null;
	notice?: string;
	/** an OpenUI page (the bank's earlier custom dashboards): the program the browser runs */
	program?: string;
	/** bars: what the tick stands for (default: the previous period) */
	prev_label?: string;
	/** why a tile has nothing to draw yet (shown quietly instead of the chart) */
	empty?: string;
	/** drawn only inside a card's pop-up (the FP&A cockpit's detail tiles), never as a card of its own */
	detail?: boolean;
};
export type SourceLabel = { table: string; label: string; system?: string };
export type Glossary = {
	metric_id: string;
	metric_name: string;
	version: number;
	status: string;
	owner: string;
	numerator?: string;
	denominator?: string;
	unit?: string;
	grain?: string;
	notes?: string;
};
export type Target = {
	metric_id: string;
	target_value: number;
	unit: string;
	direction: 'at_most' | 'at_least';
	applies_to: string;
	set_by: string;
	note?: string;
};
export type Dataset = {
	demo_version: string;
	generator_seed: number;
	scale_profile: string;
	label: string;
} | null;

async function readError(res: Response): Promise<string> {
	let msg = failText(res.status);
	try {
		const body = await res.json();
		msg = typeof body.detail === 'string' ? body.detail : (body.error ?? msg);
	} catch {
		/* keep */
	}
	return msg;
}

/** A dashboard's filters travel as one query string (e.g. "region=all&product=Auto%20Loan"); this reads it. */
export const fq = (filters: string): Record<string, string> =>
	Object.fromEntries(new URLSearchParams(filters));

export async function getJson<T>(url: string): Promise<T> {
	const res = await fetch(url, { cache: 'no-store' });
	if (!res.ok) throw new Error(await readError(res));
	return res.json() as Promise<T>;
}

export async function sendJson<T>(
	url: string,
	method: 'POST' | 'PATCH' | 'PUT' | 'DELETE',
	body?: unknown,
): Promise<T> {
	const res = await fetch(url, {
		method,
		cache: 'no-store',
		headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
	});
	if (!res.ok) throw new Error(await readError(res));
	return res.json() as Promise<T>;
}

/** A policy target applies to a headline figure only when it is stated in the same unit. */
const unitKey = (u: string) =>
	u
		.toLowerCase()
		.replace(/ per /g, '/')
		.replace('million hours', '1m h')
		.replace(/\s+/g, ' ')
		.trim();
const sameUnit = (targetUnit: string, rowUnit: string, f: Fmt) =>
	targetUnit === '%' ? f === 'pct' || f === 'pct2' : unitKey(targetUnit) === unitKey(rowUnit);

/** Opens a dashboard's detail tile in the Analyse pop-up (PackDashboard provides it): a KPI opens its month-by-month
 *  view, a statement its monthly breakdown with the statement in focus. Defined in charts.tsx. */
export { OpenDetail };

export function Kpis({
	tile,
	targets,
	glossary,
	label = 'Headline figures',
}: {
	tile: Tile;
	targets: Target[];
	glossary: Glossary[];
	label?: string;
}) {
	const open = useContext(OpenDetail);
	const opens = (tile.opens ?? {}) as Record<string, string>;
	return (
		<section className={styles.kpis} aria-label={label}>
			{tile.rows.map((r) => {
				const f = (String(r.format ?? 'number') as Fmt) || 'number';
				const target = targets.find(
					(t) => t.metric_id === r.metric_id && sameUnit(t.unit, String(r.unit ?? ''), f),
				);
				const metric = glossary.find((g) => g.metric_id === r.metric_id);
				const v =
					r.value === null ? null : Number(r.value) * (target?.unit === '%' ? 100 : 1);
				const met =
					target && v !== null
						? target.direction === 'at_most'
							? v <= target.target_value
							: v >= target.target_value
						: null;
				return (
					<div
						key={String(r.label)}
						className={`${styles.kpi} ${open && opens[String(r.label)] ? styles.kpiOpen : ''}`}
						{...(open && opens[String(r.label)]
							? {
									role: 'button',
									tabIndex: 0,
									'aria-label': `Open ${String(r.label)} by month`,
									// the figure clicked travels as a KPI focus: only a pop-up that shows several measures uses it
									onClick: () =>
										open(opens[String(r.label)]!, `kpi:${String(r.label)}`),
									onKeyDown: (e: React.KeyboardEvent) => {
										if (e.key === 'Enter' || e.key === ' ') {
											e.preventDefault();
											open(opens[String(r.label)]!, `kpi:${String(r.label)}`);
										}
									},
								}
							: {})}
						title={
							[
								metric
									? `${metric.metric_name} (${metric.status}) · owner ${metric.owner}`
									: '',
								r.how ? String(r.how) : '',
							]
								.filter(Boolean)
								.join(' · ') || undefined
						}
					>
						<span className={styles.kpiLabel}>
							{String(r.label)}
							{/* what the figure is of: its version and status ("LE-10 · working"), its period
							    ("Oct 2026", "YTD avg"), stated beside the label so it survives a short screen */}
							{r.tag ? <span className={styles.kpiTag}>{String(r.tag)}</span> : null}
						</span>
						<span className={styles.kpiVal}>
							<DotOrText
								value={fmt(r.value, f)}
								size={24}
								className={styles.kpiDots}
							/>
							{r.unit && !['USD', '%'].includes(String(r.unit)) && (
								<span className={styles.kpiUnit}>{String(r.unit)}</span>
							)}
						</span>
						{r.prev != null ? (
							<span className={styles.kpiSub}>
								<Change
									value={r.value}
									prev={r.prev}
									f={f}
									better={String(r.better ?? 'up')}
								/>{' '}
								vs {fmt(r.prev, f)}
								{r.vs ? ` ${String(r.vs)}` : ''}
							</span>
						) : r.sub ? (
							<span className={styles.kpiSub}>{String(r.sub)}</span>
						) : null}
						{target && met !== null && (
							<span
								className={`${styles.target} ${met ? styles.targetMet : styles.targetMissed}`}
							>
								Target {target.direction === 'at_most' ? '≤' : '≥'}{' '}
								{target.target_value}
								{target.unit === '%' ? '%' : ''} · {met ? 'met' : 'missed'}
							</span>
						)}
					</div>
				);
			})}
		</section>
	);
}

/** A tile whose rows carry a `facet` (owner, 19 Nov 2026: "one chart with a filter of unit"): pills above the chart
 *  pick the facet, the chart draws that facet's rows. The first facet the rows give is the default. */
export function TileBody(props: { tile: Tile; targets: Target[]; glossary?: Glossary[] }) {
	const facets = [
		...new Set(
			props.tile.rows.map((r) => r.facet).filter((x) => x !== undefined && x !== null),
		),
	].map(String);
	const [pick, setPick] = useState<string | null>(null);
	if (facets.length < 2) return <TileChart {...props} />;
	const on = pick && facets.includes(pick) ? pick : facets[0];
	return (
		<div className="flex h-full min-h-0 flex-col gap-2">
			<div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter">
				{facets.map((x) => (
					<button
						key={x}
						type="button"
						aria-pressed={x === on}
						onClick={() => setPick(x)}
						className={`rounded-full border px-2.5 py-[3px] text-[11.5px] font-medium transition-colors duration-200 ${
							x === on
								? 'border-transparent bg-[var(--ff-solid,#1c1c1f)] text-white'
								: 'border-[var(--ff-border-subtle)] bg-[var(--ff-surface)] text-[var(--ff-title)] hover:bg-[var(--ff-surface-2)]'
						}`}
					>
						{x}
					</button>
				))}
			</div>
			<div className="min-h-0 flex-1">
				<TileChart
					{...props}
					tile={{
						...props.tile,
						rows: props.tile.rows.filter((r) => String(r.facet) === on),
					}}
				/>
			</div>
		</div>
	);
}

function TileChart({
	tile,
	targets,
	glossary = [],
}: {
	tile: Tile;
	targets: Target[];
	glossary?: Glossary[];
}) {
	const f = tile.format ?? 'number';
	const t = tile.target_metric ? targets.find((x) => x.metric_id === tile.target_metric) : null;
	switch (tile.type) {
		case 'kpis':
			return (
				<Kpis
					tile={tile}
					targets={targets}
					glossary={glossary}
					label={tile.title ?? undefined}
				/>
			);
		case 'statements':
			return (
				<Statements
					rows={tile.rows}
					f={f}
					opens={typeof tile.opens === 'string' ? tile.opens : undefined}
				/>
			);
		case 'tree':
			return (
				<VarianceTree
					rows={tile.rows}
					f={f}
					better={tile.better}
					compare={tile.compare}
					metricsShown={tile.metrics_shown}
				/>
			);
		case 'waterfall_cols':
			return <WaterfallColumns rows={tile.rows} f={f} />;
		case 'sankey':
			return <Sankey rows={tile.rows} f={f} />;
		case 'boxplot':
			return <BoxPlot rows={tile.rows} f={f} />;
		case 'bullet':
			return (
				<ChartToggle
					views={[
						{
							label: 'Dots',
							render: () => (
								<TargetDots rows={tile.rows} f={f} better={tile.better ?? 'down'} />
							),
						},
						{
							label: 'Bars',
							render: () => (
								<Bullet rows={tile.rows} f={f} better={tile.better ?? 'down'} />
							),
						},
					]}
				/>
			);
		case 'driver_analysis':
			return <DriverAnalysis rows={tile.rows} f={f} />;
		case 'model_health':
			return <ModelHealth rows={tile.rows} />;
		case 'metric_explorer':
			return <MetricExplorer rows={tile.rows} f={f} />;
		case 'commentary':
			return <Commentary rows={tile.rows} f={f} />;
		case 'line':
			return (
				<LineChart
					rows={tile.rows}
					f={f}
					xType={tile.x_type}
					dashed={tile.dashed}
					order={tile.order}
					zero={!!tile.zero_axis}
					target={
						t
							? {
									value: t.target_value,
									label: `Target ${t.direction === 'at_most' ? '≤' : '≥'} ${t.target_value} (${t.set_by})`,
								}
							: null
					}
					better={tile.better}
				/>
			);
		case 'bars':
			return (
				<Bars
					rows={tile.rows}
					f={f}
					better={tile.better}
					sort={tile.sort}
					prevLabel={tile.prev_label ? `the ${tile.prev_label}` : undefined}
				/>
			);
		case 'dumbbell':
			return (
				<Dumbbell
					rows={tile.rows}
					f={f}
					better={tile.better}
					prevLabel={tile.prev_label ?? undefined}
				/>
			);
		case 'stacked':
			return <Stacked rows={tile.rows} f={f} />;
		case 'waterfall':
			// two views of the bridge (design system batch 2): the bars, and the bridge in dots
			return (
				<ChartToggle
					views={[
						{ label: 'Bars', render: () => <Waterfall rows={tile.rows} f={f} /> },
						{ label: 'Dots', render: () => <DotWaterfall rows={tile.rows} f={f} /> },
					]}
				/>
			);
		case 'heatmap':
			// rows that carry both sides per period (the peers) also draw as a slope chart (design system batch 2)
			return tile.rows.some(
				(r) => (r.evidence as { sides?: unknown[] } | undefined)?.sides?.length,
			) ? (
				<ChartToggle
					views={[
						{
							label: 'Heat map',
							render: () => <Heatmap rows={tile.rows} f={f} better={tile.better} />,
						},
						{
							label: 'Slope',
							render: () => <PeerSlope rows={tile.rows} f={f} better={tile.better} />,
						},
					]}
				/>
			) : (
				<Heatmap rows={tile.rows} f={f} better={tile.better} />
			);
		case 'paired_bars':
			return (
				<PairedBars
					rows={tile.rows}
					f={f}
					names={(tile.series as [string, string] | undefined) ?? ['Value', 'Second']}
				/>
			);
		case 'small_multiples':
			return <SmallMultiples rows={tile.rows} />;
		case 'cycle_timeline':
			return <CycleTimeline rows={tile.rows} />;
		case 'pareto':
			return (
				<ChartToggle
					views={[
						{ label: 'Dots', render: () => <ParetoDots rows={tile.rows} f={f} /> },
						{ label: 'Bars', render: () => <Pareto rows={tile.rows} f={f} /> },
					]}
				/>
			);
		case 'balance':
			return <Balance rows={tile.rows} f={f} />;
		case 'events':
			return <Events rows={tile.rows} />;
		case 'donut':
			return (
				<Donut
					rows={tile.rows}
					f={f}
					better={tile.better}
					centerLabel={tile.center_label}
					caption={tile.caption}
				/>
			);
		case 'pairbars':
			return <PairBars rows={tile.rows} f={f} series={tile.series} better={tile.better} />;
		case 'radar':
			return <Radar rows={tile.rows} f={f} better={tile.better} />;
		case 'columns':
			return (
				<Columns
					rows={tile.rows}
					f={f}
					better={tile.better}
					prevLabel={tile.prev_label ?? undefined}
				/>
			);
		case 'exposures':
			return <Exposures rows={tile.rows} f={f} />;
		case 'scenario':
			return <ScenarioPanel />;
		case 'scenario_bridge':
			return <ScenarioBridge />;
		case 'scenario_planner':
			return <ScenarioPlanner />;
		case 'forecast_table':
			return (
				<ForecastTable
					rows={tile.rows}
					opens={typeof tile.opens === 'string' ? tile.opens : undefined}
				/>
			);
		case 'variance_investigation':
			return <VarianceInvestigation rows={tile.rows} f={f} />;
		case 'burn_down':
			return <BurnDown rows={tile.rows} />;
		case 'project_progress':
			return <ProjectProgress rows={tile.rows} />;
		case 'contingency_pool':
			return <ContingencyPool rows={tile.rows} />;
		case 'exceptions':
			return <ExceptionList rows={tile.rows} />;
		case 'table':
			return (
				<Table
					rows={tile.rows}
					total={tile.total}
					allRows={tile.all_rows}
					columns={
						tile.columns ??
						Object.keys(tile.rows[0] ?? {}).map((k) => ({ key: k, label: k }))
					}
				/>
			);
		default:
			return null;
	}
}

/** The tile's sources by readable name; the table each name stands for is in its tooltip. */
export function Sources({ tile }: { tile: Tile }) {
	const labels: SourceLabel[] =
		tile.source_labels ?? tile.sources.map((t) => ({ table: t, label: t }));
	if (tile.source === 'forecast')
		return (
			<span className={styles.sources}>
				Source: approved forecast
				{tile.forecast ? ` ${tile.forecast.version}` : ''}
			</span>
		);
	return (
		<span className={styles.sources}>
			Source:{' '}
			{labels.length
				? labels.map((s, i) => (
						<span key={s.table} title={s.system ? `${s.table} · ${s.system}` : s.table}>
							{s.label}
							{i < labels.length - 1 ? ', ' : ''}
						</span>
					))
				: '—'}
		</span>
	);
}

/** A forecast tile's body: the widget drawn from the latest approved forecast, or why there is nothing to draw. */
function ForecastBody({ tile }: { tile: Tile }) {
	if (!tile.forecast)
		return (
			<p className={styles.empty}>
				{tile.notice ?? 'This forecast has no approved run, so there is nothing to show.'}
			</p>
		);
	return (
		<div className={styles.forecastBody}>
			<ForecastWidget
				kind={tile.kind as ForecastKind}
				title={tile.title ?? tile.forecast.name}
				d={tile.forecast}
			/>
		</div>
	);
}

export function TileCard({
	tile,
	glossary,
	targets,
	toolbar,
	className,
	style,
	onAnalyse,
	bare = false,
}: {
	/** a default dashboard's card (ECL Narrator layout): no sources or chat link on its face; they live in the
	    Analyse evidence and the methodology section */
	bare?: boolean;
	tile: Tile;
	glossary: Glossary[];
	targets: Target[];
	/** opens the tile large with the AI analysis (only for tiles with rows) */
	onAnalyse?: () => void;
	/** controls of the dashboard's owner (move, remove), in the tile's header */
	toolbar?: ReactNode;
	className?: string;
	/** its place on a fit grid (grid row and column span) */
	style?: CSSProperties;
}) {
	const ask = tile.ask ?? tile.question ?? `${tile.title}: what changed in this period and why?`;
	// on the dashboard's fit grid: the tile shows its compact face (secondary parts are in its Analyse pop-up)
	const onGrid = !!className?.split(' ').includes(styles.fitCard);
	const span =
		tile.span === 2
			? styles.span2
			: tile.span === 3 || tile.type === 'kpis'
				? styles.span3
				: '';
	return (
		<section
			className={`${styles.card} ${span} ${className ?? ''}`}
			style={style}
			aria-label={tile.title}
			data-fit={onGrid || undefined}
		>
			{/* the planner draws its own title, filters and panel (the owner's photo): no card head over it */}
			<header className={styles.cardHead} hidden={tile.type === 'scenario_planner'}>
				<div className={styles.cardHeadText}>
					{/* the subtitle sits behind an ⓘ beside the title (owner, 19 Nov 2026), not on the card's face */}
					<div className={styles.cardTitleRow}>
						<h2 className={styles.cardTitle}>{tile.title}</h2>
						{tile.subtitle && <InfoTip text={tile.subtitle} />}
					</div>
					{tile.source === 'ai' && (
						<p className={styles.cardNote}>
							<span className={styles.aiBadge}>AI-made</span> from the question “
							{tile.question}”
						</p>
					)}
					{tile.source === 'chat' && (
						<p className={styles.cardNote}>
							<span className={styles.aiBadge}>From chat</span>
							{tile.question ? <> “{tile.question}”</> : null}
							{tile.pinned_at
								? ` · pinned ${fmtDate(tile.pinned_at.slice(0, 10))}`
								: ''}{' '}
							· period as asked
						</p>
					)}
					{tile.source === 'chat' && tile.live === false && tile.notice && (
						<p className={styles.cardNote} role="status">
							<span className={styles.aiTag}>Snapshot</span> {tile.notice}
						</p>
					)}
					{tile.source === 'forecast' && (
						<p className={styles.cardNote}>
							<span className={styles.aiTag}>AI forecast</span>
						</p>
					)}
					{tile.source === 'pack' && tile.from_title && (
						<p className={styles.cardNote}>From {tile.from_title}</p>
					)}
				</div>
				{onAnalyse && !tile.error && tile.source !== 'forecast' && tile.rows.length > 0 && (
					<button
						type="button"
						className={styles.analyse}
						onClick={onAnalyse}
						aria-label={`Analyse ${tile.title ?? 'this tile'}`}
					>
						<span aria-hidden="true">✦</span>
						<span className={styles.analyseWord}> Analyse</span>
					</button>
				)}
				{toolbar}
			</header>
			<div className={styles.cardBody} data-no-translate>
				{tile.error ? (
					<p className={styles.error}>{tile.error}</p>
				) : !tile.rows.length && tile.empty ? (
					<p className={styles.empty}>{tile.empty}</p>
				) : tile.source === 'forecast' ||
				  (tile.source === 'widget' && tile.type === 'forecast') ? (
					<ForecastBody tile={tile} />
				) : tile.source === 'openui' ? (
					<OpenUITile program={tile.program ?? ''} />
				) : (
					<TileBody tile={tile} targets={targets} glossary={glossary} />
				)}
				{tile.note && tile.rows.length > 0 && !onGrid && (
					<p className={styles.cardNote}>{tile.note}</p>
				)}
			</div>
			{tile.sql && (
				<details className={styles.sqlBox}>
					<summary>The query these figures come from</summary>
					<pre>{tile.sql}</pre>
				</details>
			)}
			{bare ? null : (
				<footer className={styles.cardFoot}>
					<Sources tile={tile} />
					<Link className={styles.ask} href={`/chat?ask=${encodeURIComponent(ask)}`}>
						Ask about this →
					</Link>
				</footer>
			)}
		</section>
	);
}
