'use client';

/* All dashboards: the first page under Dashboards for every organisation. One card per dashboard the person may see,
   with its question and its first headline figures (the rows of its own KPI tile, never a second count), opening it
   on click. The toggle bar on top has "All dashboards" as its first stop.
   Owner, 19 Nov 2026: three cards across; only each dashboard's KPI tile is read (`tiles=kpis`), not every tile; under
   each figure its change against a year ago and against the forecast, one under the other, green when it is good
   news and red when not — only where the KPI row carries that value (`prev`, `fcst`), never guessed. */

import { DotOrText } from '@/components/home/DotNumber';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import f from '@/components/fpa/fpa.module.css';
import { fmt, setMoneySymbol, type Fmt } from './charts';
import { DashboardSwitcher } from './DashboardSwitcher';
import { NameDialog, type CustomSummary } from './CustomDashboard';
import { ComposeDialog } from './PackAnalysis';
import dynamic from 'next/dynamic';
import { ModuleTheme } from '@/core/theme/ModuleTheme';
import { getJson, sendJson, type Catalog, type Tile } from './tiles';
import styles from './packs.module.css';
import w from '@/components/widgets/widgets.module.css';
import { plainError } from '@/lib/failText';

const CockpitAll = dynamic(() =>
	import('@/features/budgeting-fpa/components/cockpit/CockpitAll').then(
		(module) => module.CockpitAll,
	),
);

type Dash = {
	id: string;
	title: string;
	question?: string;
	tiles: Tile[];
	tenant?: { display_name?: string };
};

export const ALL_DASHBOARDS_ITEM = {
	key: 'all',
	href: '/dashboards',
	title: 'All dashboards',
	kind: 'curated' as const,
};

type Row = Tile['rows'][number];

const num = (v: unknown): number | null =>
	typeof v === 'number' && Number.isFinite(v)
		? v
		: typeof v === 'string' && v.trim() !== '' && Number.isFinite(Number(v))
			? Number(v)
			: null;

/** The change of a figure against one comparison value, coloured by whether it is good news for this figure. */
const Change = ({
	value,
	base,
	vs,
	better,
	note,
}: {
	value: number;
	base: number;
	vs: string;
	better: string;
	/** said on hover: which version the comparison is against */
	note?: string;
}) => {
	const ch = base ? (value - base) / Math.abs(base) : null;
	if (ch === null) return null;
	const good = better === 'down' ? ch < 0 : ch > 0;
	const flat = Math.abs(ch) < 0.0005;
	return (
		<span
			className={`${styles.change} ${flat ? styles.changeFlat : good ? styles.changeGood : styles.changeBad}`}
			title={`against ${fmt(base, 'number')}${note ? ` (${note})` : ''}`}
		>
			{flat ? '=' : ch > 0 ? '▲' : '▼'} {ch > 0 ? '+' : ''}
			{fmt(ch, 'pct')} <span className={styles.changeVs}>vs {vs}</span>
		</span>
	);
};

/** Under a headline figure: against a year ago and against the forecast, one under the other; else its own line. */
const Changes = ({ r }: { r: Row }) => {
	const x = r as Row & { fcst?: unknown; fcst_vs?: unknown };
	const v = num(r.value);
	const prev = num(r.prev);
	const fcst = num(x.fcst);
	const better = String(r.better ?? 'up');
	if (v === null || (prev === null && fcst === null))
		return r.sub ? <span className={styles.changeSub}>{String(r.sub)}</span> : null;
	const ago = String(r.vs || 'a year ago');
	return (
		<span className={styles.changes}>
			{prev !== null && (
				<Change
					value={v}
					base={prev}
					vs={/year/.test(ago) ? 'last year' : ago}
					note={ago}
					better={better}
				/>
			)}
			{fcst !== null && (
				<Change
					value={v}
					base={fcst}
					vs={x.fcst_vs ? String(x.fcst_vs) : 'forecast'}
					note={x.fcst_vs ? String(x.fcst_vs) : undefined}
					better={better}
				/>
			)}
		</span>
	);
};

export function AllDashboards() {
	const [catalog, setCatalog] = useState<Catalog | null>(null);
	const [dashes, setDashes] = useState<Record<string, Dash | 'error'>>({});
	const [error, setError] = useState<string | null>(null);
	// with no curated dashboard: the person's own dashboards (built from the Widget Library), linked from the calm state
	const [own, setOwn] = useState<CustomSummary[]>([]);
	// the toggle bar's round + (every organisation, CLAUDE.md): compose a dashboard, or start an empty one
	const router = useRouter();
	const [composing, setComposing] = useState(false);
	const [naming, setNaming] = useState(false);
	useEffect(() => {
		getJson<Catalog>('/api/packs/dashboards')
			.then((c) => {
				setCatalog(c);
				for (const d of c.dashboards)
					getJson<Dash>(
						`/api/packs/dashboards/${encodeURIComponent(d.id)}?period=${c.default_period}&tiles=kpis`,
					)
						.then((x) => setDashes((m) => ({ ...m, [d.id]: x })))
						.catch(() => setDashes((m) => ({ ...m, [d.id]: 'error' })));
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	const none = catalog !== null && catalog.dashboards.length === 0;
	useEffect(() => {
		if (!none) return;
		getJson<{ dashboards: CustomSummary[] }>('/api/packs/custom-dashboards')
			.then((x) => setOwn(x.dashboards))
			.catch(() => setOwn([]));
	}, [none]);
	setMoneySymbol(catalog?.currency?.symbol);
	const items = [
		ALL_DASHBOARDS_ITEM,
		...(catalog?.dashboards ?? []).map((d) => ({
			key: `pack:${d.id}`,
			href: `/dashboards/${d.id}`,
			title: d.title,
			kind: 'curated' as const,
		})),
	];
	// a module with the cockpit layout (FP&A cockpit, owner decision 17 Nov 2026): its own All dashboards page; this
	// generic page stays for every other organisation (deprecated for the cockpit, not deleted)
	if (
		catalog &&
		catalog.dashboards.length &&
		catalog.dashboards.every((d) => d.layout === 'cockpit')
	)
		return (
			<ModuleTheme
				module={
					catalog.dashboards.every(
						(entry) => entry.module === catalog.dashboards[0].module,
					)
						? catalog.dashboards[0].module
						: undefined
				}
			>
				<CockpitAll catalog={catalog} dashes={dashes} />
			</ModuleTheme>
		);
	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<DashboardSwitcher items={items} current="all" onNew={() => setComposing(true)} />
				{composing && catalog && (
					<ComposeDialog
						examples={catalog.dashboards
							.map((d) => d.question)
							.filter((q): q is string => !!q)
							.slice(0, 3)}
						period={catalog.default_period}
						filters=""
						onClose={() => setComposing(false)}
						onEmpty={() => {
							setComposing(false);
							setNaming(true);
						}}
						onCreated={(newId) => {
							setComposing(false);
							router.push(
								`/dashboards/mine/${newId}?period=${catalog.default_period}`,
							);
						}}
					/>
				)}
				{naming && catalog && (
					<NameDialog
						heading="New dashboard"
						action="Create dashboard"
						initial=""
						onCancel={() => setNaming(false)}
						onSubmit={async (title) => {
							const d = await sendJson<CustomSummary>(
								'/api/packs/custom-dashboards',
								'POST',
								{ title },
							);
							setNaming(false);
							router.push(
								`/dashboards/mine/${d.id}?period=${catalog.default_period}&edit=1`,
							);
						}}
					/>
				)}
				<div className={styles.top}>
					<div className={styles.titleRow}>
						<h1 className={styles.h1}>All dashboards</h1>
					</div>
				</div>
				{/* nothing set up yet (e.g. an FP&A organisation while the old FP&A dashboards are off): a calm pointer
				    to the Widget Library, never an error colour */}
				{(catalog && catalog.dashboards.length === 0) ||
				(error && /no dashboards have been set up/i.test(error)) ? (
					<section className={w.calm} aria-label="No dashboards yet">
						<h2>No dashboards set up yet</h2>
						<p>
							Build your own from the Widget Library: governed finance widgets, read
							in your own scope. Add one to a dashboard of your own.
						</p>
						{own.length ? (
							<p>
								Your dashboards:{' '}
								{own.map((d, i) => (
									<span key={d.id}>
										<Link className={w.link} href={`/dashboards/mine/${d.id}`}>
											{d.title}
										</Link>
										{i < own.length - 1 ? ', ' : ''}
									</span>
								))}
							</p>
						) : null}
						<Link href="/widgets" className={w.inkBtn}>
							Open the Widget Library
						</Link>
					</section>
				) : error ? (
					<p className={styles.error}>{error}</p>
				) : null}
				<div className={styles.allThree}>
					{(catalog?.dashboards ?? []).map((d) => {
						const got = dashes[d.id];
						const kp =
							got && got !== 'error'
								? got.tiles.find((t) => t.type === 'kpis')
								: null;
						return (
							<Link key={d.id} href={`/dashboards/${d.id}`} className={f.tile}>
								<div className={f.tileTop}>
									<div>
										<h2 className={f.tileTitle}>{d.title}</h2>
										{d.question ? (
											<p className={f.tileQ}>{d.question}</p>
										) : null}
									</div>
								</div>
								{kp ? (
									<div className={f.minis}>
										{kp.rows.slice(0, 3).map((r) => (
											<div key={String(r.label)} className={f.mini}>
												<span className={f.miniLabel}>
													{String(r.label)}
													{r.tag ? (
														<span className={styles.kpiTag}>
															{String(r.tag)}
														</span>
													) : null}
												</span>
												<span className={f.miniValue}>
													<DotOrText
														value={fmt(
															r.value,
															(String(r.format ?? 'number') as Fmt) ||
																'number',
														)}
														size={20}
													/>
													{/* the unit, as on the dashboard's own KPI row */}
													{r.unit &&
													!['USD', '%'].includes(String(r.unit)) ? (
														<span className={styles.kpiUnit}>
															{String(r.unit)}
														</span>
													) : null}
												</span>
												<Changes r={r} />
											</div>
										))}
									</div>
								) : (
									<p className={styles.metaMuted}>
										{got === 'error'
											? 'Could not be read just now.'
											: got
												? ''
												: 'Loading…'}
									</p>
								)}
								<div className={f.tileFoot}>
									<span />
									<span className={f.open}>Open dashboard →</span>
								</div>
							</Link>
						);
					})}
				</div>
			</div>
		</div>
	);
}
