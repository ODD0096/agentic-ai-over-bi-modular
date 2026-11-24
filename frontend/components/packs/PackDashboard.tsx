'use client';

/* An organisation's curated dashboards (its dashboard pack). The API runs each tile's query on the organisation's own
   database and returns the rows; this page draws them, states every derived value on its face, and shows where each
   tile comes from (tables, metric definitions and their status, policy targets, the dataset version). */

import { DashboardForecastRow } from '@/components/predict/ForecastWidget';
import { useCallback, useEffect, useState } from 'react';
import dynamic from 'next/dynamic';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { fmtDate, setMoneySymbol, FitContext, OpenDetail } from './charts';
import { StatementsWorkspace } from './StatementsWorkspace';
import { CustomDashboard, NameDialog, type CustomSummary } from './CustomDashboard';
import { DashboardSwitcher, type SwitcherItem } from './DashboardSwitcher';
import { ExportMenu } from './ExportMenu';
import { AnalyseModal, ComposeDialog, scopeLine } from './PackAnalysis';
import {
	Kpis,
	TileCard,
	getJson,
	sendJson,
	type Catalog,
	type Dataset,
	type Glossary,
	type Target,
	type Tile,
} from './tiles';
import { SmallMultiples } from './SmallMultiples';
import styles from './packs.module.css';
import { ModuleTheme } from '@/core/theme/ModuleTheme';
import { dashboardQuery, usePrefetchLikelyNext } from './prefetch';
import { DashContext, MetricExplorer } from './MetricExplorer';
import { useTenant } from '@/lib/tenant/context';
import { legacyFpaOn } from '@/lib/tenant/types';

const CockpitDashboard = dynamic(() =>
	import('@/features/budgeting-fpa/components/cockpit/CockpitDashboard').then(
		(module) => module.CockpitDashboard,
	),
);

// a module's own tools under its dashboard's tiles (Budgeting & FP&A), loaded only where they are used
const FpaWorkbench = dynamic(() =>
	import('@/components/fpa/Workbench').then((m) => m.FpaWorkbench),
);
// the WS4 variance worklist under Performance & Variance (FF-V-08a): the cases a reviewer works through
const VarianceWorklist = dynamic(() =>
	import('@/components/work/VarianceWorklist').then((m) => m.VarianceWorklist),
);

type Dashboard = {
	id: string;
	title: string;
	module?: string | null;
	/** the dashboard's money symbol (a module's own currency), else the catalog's */
	currency?: { code: string; symbol: string } | null;
	/** a dashboard that runs on its own fixed period: its one period is shown as the current window, not chosen */
	fixed_period?: boolean;
	/** the catalog's filters this dashboard's figures use; absent: all of them (a filter that changes nothing is
	 *  not offered) */
	filter_ids?: string[];
	/** the dashboard's own periods (a module's dashboards), else the catalog's */
	periods?: { value: string; label: string }[];
	/** the line under the title of such a dashboard, e.g. "Actuals to Oct 2026 · EUR" */
	window_label?: string | null;
	/** short verdicts on the dashboard, each from a row (e.g. "Risk level: Critical"), shown beside the title */
	badges?: { label: string; value: string; tone?: string }[];
	question?: string;
	/** one line under the title of a module's dashboard (e.g. "Financial & operational performance") */
	subtitle?: string | null;
	/** the module asks for the line under the title: organisation, subtitle, window and version badges */
	header_meta?: boolean;
	/** an invisible 12-column grid below the KPI row that fills the screen: its rows' heights as fractions */
	fit?: number[] | null;
	notice?: string;
	tenant?: { display_name?: string };
	/** snapshot: balances at month-ends, compared at two dates; flow: activity over two spans */
	basis?: 'snapshot' | 'flow';
	period: string;
	period_label: string;
	windows: Record<string, string>;
	filters: Record<string, string>;
	tiles: Tile[];
	glossary: Glossary[];
	targets: Target[];
	dataset: Dataset;
};

/** The compared period beside the title (CLAUDE.md hard rule 2, owner 18 Nov 2026): two dates for balances
    ("30 Nov 2026 vs 30 Sep 2026"), two spans for activity; a span compared with its budget has no previous span. */
function comparedPeriod(
	basis: Dashboard['basis'],
	w: Record<string, string> | undefined,
): string | null {
	if (!w?.cur_end) return null;
	if (basis === 'snapshot')
		return w.prev_end ? `${fmtDate(w.cur_end)} vs ${fmtDate(w.prev_end)}` : fmtDate(w.cur_end);
	const span = (a: string, b: string) =>
		`${a.slice(0, 4) === b.slice(0, 4) ? fmtDate(a).replace(/ \d{4}$/, '') : fmtDate(a)} – ${fmtDate(b)}`;
	if (!w.cur_start) return fmtDate(w.cur_end);
	return w.prev_start && w.prev_end
		? `${span(w.cur_start, w.cur_end)} vs ${span(w.prev_start, w.prev_end)}`
		: span(w.cur_start, w.cur_end);
}

let customsCache: CustomSummary[] | null = null;

/** The fit grid's rows (owner, 18 Nov 2026: "the grid scales with the number of tiles"): the tiles grouped by their
 *  `row`, each row as tall as its fraction in `fit` (1 when not given) and its tiles as wide as their `cols` weight
 *  (equal when not given), so a row of five and a row of two both fill the width with no empty place. */
function fitRows(tiles: Tile[], fit: number[]) {
	const by = new Map<number, Tile[]>();
	for (const t of tiles) {
		const r = t.row ?? 1;
		by.set(r, [...(by.get(r) ?? []), t]);
	}
	return [...by.entries()]
		.sort((a, b) => a[0] - b[0])
		.map(([r, list]) => ({ tiles: list, fr: fit[r - 1] ?? 1 }));
}

export function PackDashboard({ dashId, customId }: { dashId?: string; customId?: string }) {
	const router = useRouter();
	const pathname = usePathname();
	const params = useSearchParams();
	const legacyOn = legacyFpaOn(useTenant());
	// the catalogue changes with Admin, not with a click: read once and kept across pages (it was read on every visit)
	const catalogQuery = useQuery({
		queryKey: ['packs', 'catalog'],
		queryFn: () => getJson<Catalog>('/api/packs/dashboards'),
		staleTime: 10 * 60_000,
	});
	const catalog = catalogQuery.data ?? null;
	// the organisation's own filters (any number of filters, e.g. region and product); the period is read below,
	// once the dashboard is known (a dashboard may offer its own periods and open on its own default)
	const filterValues: Record<string, string> = Object.fromEntries(
		(catalog?.filters ?? []).map((f) => [f.id, params.get(f.id) ?? 'all']),
	);
	const filters = new URLSearchParams(filterValues).toString();
	// a dashboard this person may not see (another module, or not pushed to their function) opens their first one
	const allowed = !dashId || !catalog || catalog.dashboards.some((d) => d.id === dashId);
	const id = customId
		? undefined
		: allowed
			? (dashId ?? catalog?.dashboards[0]?.id)
			: catalog?.dashboards[0]?.id;
	useEffect(() => {
		if (!customId && !allowed)
			router.replace(id ? '/dashboards/' + encodeURIComponent(id) : '/dashboards');
	}, [allowed, customId, id, router]);
	const current = catalog?.dashboards.find((d) => d.id === id);
	const period =
		params.get('period') ??
		(customId ? undefined : current?.default_period) ??
		catalog?.default_period ??
		'';
	// the person's own dashboards and the ones shared in their organisation, after the curated ones
	// the person's own dashboards survive page changes (a module cache), so the switcher knows them at once
	const [customs, setCustoms] = useState<CustomSummary[]>(customsCache ?? []);
	const [customsReady, setCustomsReady] = useState(customsCache !== null);
	const [naming, setNaming] = useState(false);
	const [composing, setComposing] = useState(false);
	const [analysing, setAnalysing] = useState<Tile | null>(null);
	// a detail tile opened from a KPI or a statement, with the statement in focus
	const [focus, setFocus] = useState<string | undefined>(undefined);

	const loadCustoms = useCallback(() => {
		getJson<{ dashboards: CustomSummary[] }>('/api/packs/custom-dashboards')
			.then((d) => {
				customsCache = d.dashboards;
				setCustoms(d.dashboards);
				setCustomsReady(true);
			})
			.catch(() => {
				setCustoms(customsCache ?? []);
				setCustomsReady(true);
			});
	}, []);
	useEffect(loadCustoms, [loadCustoms]);

	// the figures, kept per dashboard, period and filters: coming back shows them at once (refreshed behind), and a
	// change of period keeps the last figures on screen, dimmed, until the new ones arrive
	const isCockpit =
		catalog?.dashboards.find((d) => d.id === id)?.layout === 'cockpit' && !customId;
	const dashQuery = useQuery({
		...dashboardQuery<Dashboard>(id ?? '', period, filterValues),
		// a cockpit dashboard reads its own figures (CockpitDashboard)
		enabled: Boolean(id && catalog && period) && !isCockpit,
		placeholderData: keepPreviousData,
	});
	const dash = dashQuery.data ?? null;
	const error = (catalogQuery.error ?? dashQuery.error)?.message ?? null;

	// a link such as /dashboards/credit-risk?tile=countries (from the home page) opens that tile's analysis once
	const tileParam = params.get('tile');
	const [openedTile, setOpenedTile] = useState<string | null>(null);
	if (dash && tileParam && openedTile !== tileParam) {
		const t = dash.tiles.find((x) => x.id === tileParam && x.rows.length > 0);
		if (t) {
			setOpenedTile(tileParam);
			setAnalysing(t);
		}
	}

	const setParam = useCallback(
		(k: string, v: string) => {
			const q = new URLSearchParams(params.toString());
			q.set(k, v);
			router.replace(`${pathname}?${q}`, { scroll: false });
		},
		[params, pathname, router],
	);

	// while the figures on screen answer another request, they are dimmed
	const loading = (dashQuery.isPlaceholderData || (dashQuery.isFetching && !dash)) && !error;
	// money in this dashboard's currency (charts and figures read it while they render below)
	setMoneySymbol(dash?.currency?.symbol ?? catalog?.currency?.symbol);
	const kpis = dash?.tiles.find((t) => t.type === 'kpis');
	const rest = dash?.tiles.filter((t) => t !== kpis && !t.detail) ?? [];
	const qs = new URLSearchParams({ period, ...filterValues }).toString();
	const switcherItems: SwitcherItem[] = [
		// "All dashboards" (one card per dashboard) is the toggle bar's first stop for every organisation
		{ key: 'all', href: '/dashboards', title: 'All dashboards', kind: 'curated' as const },
		...(catalog?.dashboards ?? []).map((d) => ({
			key: `pack:${d.id}`,
			href: `/dashboards/${d.id}?${qs}`,
			title: d.title,
			kind: 'curated' as const,
		})),
		...customs.map((c) => ({
			key: `mine:${c.id}`,
			href: `/dashboards/mine/${c.id}?${qs}`,
			title: c.title,
			kind: 'own' as const,
			note: c.mine
				? c.shared
					? 'Yours, shared with your organisation'
					: 'Yours'
				: `Shared by ${c.owner_name ?? 'a colleague'}`,
		})),
	];
	const divisionLabel = (catalog?.filters ?? [])
		.map((f) =>
			filterValues[f.id] === 'all'
				? f.all_label
				: (f.options.find((o) => o.value === filterValues[f.id])?.label ??
					filterValues[f.id]),
		)
		.join(' · ');
	const currentKey = customId ? `mine:${customId}` : id ? `pack:${id}` : undefined;
	const fixedPeriod =
		!customId && !!((dash?.id === id && dash?.fixed_period) || current?.fixed_period);
	// the filters this dashboard's figures use (a filter that changes nothing is not offered)
	const usedFilters = customId
		? undefined
		: ((dash?.id === id ? dash?.filter_ids : undefined) ?? current?.filter_ids);
	const shownFilters = (catalog?.filters ?? []).filter(
		(f) => !usedFilters || usedFilters.includes(f.id),
	);
	// every dashboard shows its time period: its own periods (else the organisation's); a period carried over from
	// another dashboard that this one does not offer is answered with this one's default, which is then marked
	const ownPeriods = customId
		? undefined
		: ((dash?.id === id ? dash?.periods : undefined) ?? current?.periods);
	const periods = ownPeriods ?? catalog?.periods ?? [];
	// what is likely clicked next (this dashboard's other periods, its neighbours) is read while the browser is idle
	usePrefetchLikelyNext({
		ready: Boolean(dash) && !dashQuery.isPlaceholderData && !isCockpit && !fixedPeriod,
		dashId: id,
		period,
		filterValues,
		periods: periods.map((p) => p.value),
		dashboardIds: (catalog?.dashboards ?? [])
			.filter((d) => d.layout !== 'cockpit')
			.map((d) => d.id),
	});
	const activePeriod = periods.some((p) => p.value === period)
		? period
		: dash?.id === id && dash?.period
			? dash.period
			: period;
	// one period (or a fixed one): shown as the current window, not a choice
	const shownPeriods = fixedPeriod
		? periods.filter((p) => p.value === activePeriod).slice(0, 1)
		: periods;
	const singlePeriod = shownPeriods.length === 1;

	const createDashboard = async (title: string) => {
		const d = await sendJson<CustomSummary>('/api/packs/custom-dashboards', 'POST', { title });
		setNaming(false);
		loadCustoms();
		router.push(
			`/dashboards/mine/${d.id}?${new URLSearchParams({ period, ...filterValues, edit: '1' })}`,
		);
	};

	const controls = (
		<div className={styles.controls}>
			{shownFilters.map((f) => (
				<select
					key={f.id}
					className={styles.select}
					value={filterValues[f.id] ?? 'all'}
					onChange={(e) => setParam(f.id, e.target.value)}
					aria-label={f.label}
				>
					<option value="all">{f.all_label}</option>
					{f.options.map((o) => (
						<option key={o.value} value={o.value}>
							{o.label}
						</option>
					))}
				</select>
			))}
			{/* a fixed-period dashboard that names its own window (a what-if year, processes as they stand) offers no
			    period: the window is said under the title */}
			{fixedPeriod && dash?.id === id && dash?.window_label ? null : singlePeriod ? (
				<div className={styles.pills} role="group" aria-label="Period">
					<span
						className={styles.pillOn}
						aria-current="true"
						title="The one period this dashboard covers"
						style={{ cursor: 'default' }}
					>
						{shownPeriods[0].label}
					</span>
				</div>
			) : (
				<div className={styles.pills} role="radiogroup" aria-label="Period">
					{shownPeriods.map((p) => (
						<button
							key={p.value}
							type="button"
							role="radio"
							aria-checked={activePeriod === p.value}
							className={activePeriod === p.value ? styles.pillOn : styles.pill}
							onClick={() => setParam('period', p.value)}
						>
							{p.label}
						</button>
					))}
				</div>
			)}
			<ExportMenu
				dashboardId={currentKey?.replace(/^pack:/, '')}
				dashboards={switcherItems.map((x) => ({
					id: x.key.replace(/^pack:/, ''),
					title: x.title,
				}))}
				period={period}
				filters={filters}
			/>
		</div>
	);

	// the FP&A cockpit (owner decision, 17 Nov 2026): a module with ``layout: cockpit`` is drawn by its own page; this
	// generic layout stays for every other module (deprecated for the cockpit, not deleted)
	if (catalog && id && !customId && current?.layout === 'cockpit')
		return (
			<ModuleTheme module={current.module}>
				<CockpitDashboard dashId={id} catalog={catalog} />
			</ModuleTheme>
		);

	return (
		<ModuleTheme module={current?.module} className={styles.page}>
			<div className={`${styles.inner} ${dash?.fit?.length ? styles.fitPage : ''}`}>
				{catalog && (
					<DashboardSwitcher
						ready={customsReady}
						items={switcherItems}
						current={currentKey}
						onNew={() => setComposing(true)}
					/>
				)}
				{composing && (
					<ComposeDialog
						examples={[
							...(catalog?.dashboards ?? [])
								.map((d) => d.question)
								.filter((q): q is string => !!q),
							...(catalog?.dashboards ?? [])
								.filter((d) => !d.question && d.id !== id)
								.map(
									(d) =>
										`${d.title}: the figures that moved most this period, and why`,
								),
						].slice(0, 3)}
						period={period}
						filters={filters}
						onClose={() => setComposing(false)}
						onEmpty={() => {
							setComposing(false);
							setNaming(true);
						}}
						onCreated={(newId) => {
							setComposing(false);
							loadCustoms();
							router.push(
								`/dashboards/mine/${newId}?${new URLSearchParams({ period, ...filterValues })}`,
							);
						}}
					/>
				)}
				{analysing && id && dash && (
					<AnalyseModal
						dashId={id}
						tile={analysing}
						{...(['variance_investigation', 'burn_down', 'project_progress'].includes(
							analysing.type,
						)
							? { wide: true }
							: {})}
						{...(analysing.id === 'explorer'
							? {
									wide: true,
									selfContained: true,
									visual: (
										<DashContext.Provider
											value={{
												dashId: id,
												period: period ?? '',
												filters,
												tileRows: (tid) =>
													dash.tiles.find((t) => t.id === tid)?.rows ??
													[],
											}}
										>
											{/* the charts fill their boxes, as on the dashboard */}
											<FitContext.Provider value={true}>
												<MetricExplorer
													rows={analysing.rows}
													f="number"
													focus={focus}
													single
												/>
											</FitContext.Provider>
										</DashContext.Provider>
									),
								}
							: {})}
						{...(analysing.type === 'small_multiples'
							? {
									wide: true,
									visual: (
										<SmallMultiples
											key={focus ?? ''}
											rows={analysing.rows}
											focus={focus}
										/>
									),
								}
							: {})}
						{...(analysing.id === 'stmt_months'
							? {
									wide: true,
									visual: (
										<StatementsWorkspace rows={analysing.rows} focus={focus} />
									),
								}
							: {})}
						kpis={kpis}
						targets={dash.targets}
						glossary={dash.glossary}
						period={period}
						filters={filters}
						scope={scopeLine(dash.tenant?.display_name, divisionLabel, dash.windows)}
						onClose={() => {
							setAnalysing(null);
							setFocus(undefined);
						}}
					/>
				)}
				{naming && (
					<NameDialog
						heading="New dashboard"
						action="Create dashboard"
						initial=""
						onCancel={() => setNaming(false)}
						onSubmit={createDashboard}
					/>
				)}
				{customId ? (
					<CustomDashboard
						key={customId}
						id={customId}
						period={period}
						filters={filters}
						controls={controls}
						onListChange={loadCustoms}
					/>
				) : (
					<>
						<div className={styles.top}>
							<div className={styles.titleBlock}>
								<div className={styles.titleRow}>
									<h1 className={styles.h1} title={dash?.question ?? undefined}>
										{dash?.title ?? current?.title ?? 'Dashboards'}
									</h1>
								</div>
								{/* the compared period, as a line under the title so the filters keep their place beside it; a
								    module dashboard with its own line under the title names its window there */}
								{/* the window a dashboard names itself (a what-if year, processes as they stand) replaces the
								    compared period. No status chips under the title on any dashboard (owner, 20 Nov 2026: close
								    status, data loaded and forecast version chips removed, a rule) */}
								{dash &&
									dash.id === id &&
									!dash.header_meta &&
									(dash.window_label ||
										comparedPeriod(dash.basis, dash.windows)) && (
										<div className={styles.metaLine}>
											{dash.window_label ? (
												<span
													className={styles.metaMuted}
													aria-label="Window"
												>
													{dash.window_label}
												</span>
											) : comparedPeriod(dash.basis, dash.windows) ? (
												<span
													className={styles.metaMuted}
													aria-label="Compared period"
												>
													{comparedPeriod(dash.basis, dash.windows)}
												</span>
											) : null}
										</div>
									)}
								{dash?.header_meta && dash.id === id ? (
									<div className={styles.metaLine}>
										{dash.tenant?.display_name && (
											<span className={styles.metaOrg}>
												{dash.tenant.display_name}
											</span>
										)}
										{dash.subtitle && (
											<span className={styles.metaMuted}>
												{dash.subtitle}
											</span>
										)}
										{dash.window_label && (
											<span className={styles.metaMuted}>
												{dash.window_label}
											</span>
										)}
									</div>
								) : null}
							</div>
							{controls}
						</div>
						{dash?.notice && dash.notice.length > 48 && (
							<p className={styles.notice}>{dash.notice}</p>
						)}
						{error && <p className={styles.error}>{error}</p>}
						{catalog && !catalog.dashboards.length && !customId ? (
							<div className={styles.notice} role="status">
								You don&apos;t have access to any dashboard yet. Ask your
								administrator for a role that includes one.
							</div>
						) : null}
						{!dash &&
							!error &&
							!(catalog && !catalog.dashboards.length && !customId) && (
								<div className={styles.grid}>
									{[0, 1, 2, 3, 4, 5].map((i) => (
										<div key={i} className={styles.skeleton} />
									))}
								</div>
							)}
						{dash && (
							<DashContext.Provider
								value={{
									dashId: id ?? '',
									period: period ?? '',
									filters,
									tileRows: (tid) =>
										dash.tiles.find((t) => t.id === tid)?.rows ?? [],
								}}
							>
								<OpenDetail.Provider
									value={(tid, f) => {
										const t = dash.tiles.find((x) => x.id === tid);
										if (t) {
											// a KPI's own label (kpi:…) is a focus only for the small multiples (the measure to
											// show); other pop-ups open as before, without a focus
											setFocus(
												f?.startsWith('kpi:')
													? t.type === 'small_multiples'
														? f.slice(4)
														: undefined
													: f,
											);
											setAnalysing(t);
										}
									}}
								>
									<div
										className={dash.fit?.length ? styles.fitBody : undefined}
										style={{
											opacity: loading ? 0.55 : 1,
											transition: 'opacity 0.15s',
										}}
										aria-busy={loading}
									>
										{/* a KPI tile marked detail stays out of the row (Scenario Planning, the owner's photo) */}
										{kpis &&
											!kpis.detail &&
											(kpis.error ? (
												<p className={styles.error}>{kpis.error}</p>
											) : (
												<Kpis
													tile={kpis}
													targets={dash.targets}
													glossary={dash.glossary}
												/>
											))}
										{dash.fit?.length ? (
											// the fit grid (owner, 18 Nov 2026): no lines of its own, the rest of the screen in
											// rows of the given fractions, each tile in its row and columns; never a scroll
											<FitContext.Provider value>
												<div className={styles.fitGrid}>
													{fitRows(rest, dash.fit).map(
														({ tiles, fr }, i) => (
															<div
																key={i}
																className={styles.fitRow}
																style={{
																	flexGrow: fr,
																	gridTemplateColumns: tiles
																		.map(
																			(t) =>
																				`minmax(0, ${t.cols ?? 1}fr)`,
																		)
																		.join(' '),
																}}
															>
																{tiles.map((t) => (
																	<TileCard
																		key={t.id}
																		tile={t}
																		glossary={dash.glossary}
																		targets={dash.targets}
																		onAnalyse={() =>
																			setAnalysing(t)
																		}
																		className={`${styles.fitCard} ${t.type === 'kpis' ? styles.fitStrip : ''}`}
																		bare
																	/>
																))}
															</div>
														),
													)}
												</div>
											</FitContext.Provider>
										) : (
											<div className={styles.grid} style={{ marginTop: 12 }}>
												{rest.map((t) => (
													<TileCard
														key={t.id}
														tile={t}
														glossary={dash.glossary}
														targets={dash.targets}
														onAnalyse={() => setAnalysing(t)}
														bare
													/>
												))}
											</div>
										)}
										{/* forecasts an administrator placed on this dashboard's Forecast row */}
										{id && !customId ? (
											<DashboardForecastRow
												dashId={id}
												gridClass={styles.grid}
											/>
										) : null}
										{dash.module === 'budgeting_fpa' &&
										id === 'fpa-performance' &&
										!customId ? (
											<section
												className={styles.card}
												style={{ marginTop: 14 }}
											>
												<VarianceWorklist />
											</section>
										) : null}
										{dash.module === 'budgeting_fpa' && id && legacyOn ? (
											<div style={{ marginTop: 14 }}>
												<FpaWorkbench dashId={id} />
											</div>
										) : null}
										{/* methodology and sources: in each tile's Analyse evidence (owner, 12 Nov 2026) */}
									</div>
								</OpenDetail.Provider>
							</DashContext.Provider>
						)}
					</>
				)}
			</div>
		</ModuleTheme>
	);
}
