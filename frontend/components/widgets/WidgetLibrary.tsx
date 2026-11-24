'use client';

/* The Widget Library (Step 02 §6): find a governed widget by what it answers, see its real result in your own scope,
   save your configuration, and add it to one of your dashboards. Discovery cards show a small live preview or a calm
   status; a card opens a centered glass pop-up (never a side drawer) with the supported filters, the result, its
   evidence and the actions. Everything shown is a row of a server result; nothing is computed here. Widgets you may
   not read do not appear, not even in the counts. */

import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getJson, sendJson } from '@/components/packs/tiles';
import type {
	Library,
	ScopeOptions,
	WidgetInstance,
	WidgetResult,
	WidgetSummary,
} from '@/types/widgets';
import { WidgetInspector } from './WidgetInspector';
import { InspectorExtra, hasInspectorExtra } from '@/components/optimization/InspectorExtra';
import { WidgetRenderer } from './WidgetRenderer';
import { VALUE_CLASS_TEXT, WidgetBasis } from './WidgetStatus';
import styles from './widgets.module.css';
import { plainError } from '@/lib/failText';

const API = '/api/widgets';

export const CATEGORY_TEXT: Record<string, string> = {
	financial_kpi: 'Financial KPIs',
	performance: 'Performance',
	planning: 'Planning',
	ai_insight: 'AI insight',
	financial_model: 'Financial model',
	control_evidence: 'Evidence and control',
};

const PROVIDER_TEXT: Record<string, string> = {
	finance_view: 'Finance view',
	registered_metric: 'Registered metric',
	forecast_run: 'Approved forecast',
	derived_server_result: 'Derived',
	contract_only: 'Definition only',
	approved_query: 'Approved query',
};

/** How a filter value reads (labels only; never a figure). */
export const VALUE_TEXT: Record<string, string> = {
	all: 'All',
	month: 'Last closed month',
	qtd: 'Quarter to date',
	ytd: 'Year to date',
	year: 'Last 12 months',
	revenue_period: 'Revenue in the period',
	ebitda_period: 'EBITDA in the period',
	revenue_fy: 'Revenue, next 12 months',
	ebitda_fy: 'EBITDA, next 12 months',
	ebitda_margin: 'EBITDA margin',
	min_cash: 'Lowest month-end cash',
	target_gap: 'Budget submitted',
	approved: 'Approved budget',
	booked: 'Booked actuals',
	committed: 'Open commitments',
	available: 'Budget still available',
	open_cases: 'Open material variances',
	reconciled: 'Entities reconciled',
	revenue_months: 'Revenue by month',
	ebitda_months: 'EBITDA by month',
	revenue_path: 'Revenue: actual, forecast and budget',
	ebitda_path: 'EBITDA: actual and forecast',
	cash_path: 'Closing cash against the minimum',
	official_forecast: 'Official forecast',
	forecast_path: 'Forecast with its 80% band',
	next_value: 'Next month with its band',
	ebitda_bridge: 'EBITDA from budget to actual',
	ebitda_by_unit: 'EBITDA by business unit',
	available_by_unit: 'Budget available by business unit',
	ebitda: 'EBITDA',
	revenue: 'Revenue',
	net_profit: 'Net profit',
	closing_cash: 'Closing cash',
	min_closing_cash: 'Lowest closing cash',
	budget: 'Approved budget',
	prior_year: 'Same months last year',
};
const label = (v: string) => VALUE_TEXT[v] ?? v.replace(/_/g, ' ');

export const newKey = () =>
	`ui-${typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`}`;

export type Config = Record<string, string>;
type CustomDash = { id: number; title: string; mine: boolean };

export function Controls({
	def,
	config,
	scope,
	onChange,
}: {
	def: WidgetSummary;
	config: Config;
	scope: ScopeOptions | null;
	onChange: (c: Config) => void;
}) {
	const fields = Object.entries(def.filter_schema).filter(([, f]) => f.type !== 'int');
	if (!fields.length) return null;
	return (
		<>
			{fields.map(([name, f]) => {
				const opts =
					f.type === 'scope_entity'
						? [{ value: 'all', label: 'All in your scope' }, ...(scope?.entities ?? [])]
						: f.type === 'scope_unit'
							? [
									{ value: 'all', label: 'All in your scope' },
									...(scope?.units ?? []),
								]
							: f.type === 'prediction'
								? (scope?.predictions ?? [])
								: (f.values ?? []).map((v) => ({ value: v, label: label(v) }));
				const value = config[name] ?? String(f.default ?? opts[0]?.value ?? '');
				return (
					<label key={name} className={styles.field}>
						{f.label}
						<select
							value={value}
							onChange={(e) => onChange({ ...config, [name]: e.target.value })}
						>
							{opts.map((o) => (
								<option key={o.value} value={o.value}>
									{o.label}
								</option>
							))}
						</select>
					</label>
				);
			})}
		</>
	);
}

/** The pop-up of one widget: filters, the live result, evidence, save and add to a dashboard. */
export function WidgetPreview({
	def,
	instance,
	scope,
	onClose,
	onSaved,
}: {
	def: WidgetSummary;
	instance?: WidgetInstance | null;
	scope: ScopeOptions | null;
	onClose: () => void;
	onSaved?: () => void;
}) {
	const router = useRouter();
	const initial = useMemo(
		() =>
			Object.fromEntries(
				Object.entries(instance?.saved_config ?? {}).map(([k, v]) => [k, String(v)]),
			) as Config,
		[instance],
	);
	const [config, setConfig] = useState<Config>(initial);
	const [result, setResult] = useState<WidgetResult | null>(null);
	const [loading, setLoading] = useState(true);
	const [note, setNote] = useState<string | null>(null);
	const [saved, setSaved] = useState<WidgetInstance | null>(instance ?? null);
	const [picking, setPicking] = useState<CustomDash[] | null>(null);
	const [busy, setBusy] = useState(false);

	useEffect(() => {
		let live = true;
		setLoading(true);
		sendJson<WidgetResult>(`${API}/preview`, 'POST', {
			logical_id: def.logical_id,
			...(instance?.source_policy === 'pin_versions' ? { revision: instance.revision } : {}),
			config,
		})
			.then((r) => live && setResult(r))
			.catch((e: Error) => live && setNote(plainError(e)))
			.finally(() => live && setLoading(false));
		return () => {
			live = false;
		};
	}, [def.logical_id, config, instance]);

	const changed = JSON.stringify(config) !== JSON.stringify(initial);
	const ensureSaved = useCallback(async (): Promise<WidgetInstance> => {
		if (saved && !changed) return saved;
		if (saved && saved.mine)
			return sendJson<WidgetInstance>(`${API}/instances/${saved.instance_id}`, 'PATCH', {
				expected_version: saved.version,
				config,
			});
		return sendJson<WidgetInstance>(`${API}/instances`, 'POST', {
			logical_id: def.logical_id,
			config,
			idempotency_key: newKey(),
		});
	}, [saved, changed, config, def.logical_id]);

	const save = async () => {
		setBusy(true);
		try {
			const s = await ensureSaved();
			setSaved(s);
			setNote('Saved to My widgets, with these filters.');
			onSaved?.();
		} catch (e) {
			setNote(plainError(e));
		} finally {
			setBusy(false);
		}
	};
	const choose = async () => {
		setBusy(true);
		try {
			const l = await getJson<{ dashboards: CustomDash[] }>('/api/packs/custom-dashboards');
			setPicking(l.dashboards.filter((d) => d.mine));
		} catch (e) {
			setNote(plainError(e));
		} finally {
			setBusy(false);
		}
	};
	const place = async (dash: CustomDash | null) => {
		setBusy(true);
		try {
			const target =
				dash ??
				(await sendJson<CustomDash>('/api/packs/custom-dashboards', 'POST', {
					title: 'My widgets',
				}));
			const s = await ensureSaved();
			setSaved(s);
			await sendJson(`${API}/placements`, 'POST', {
				instance_id: s.instance_id,
				host_kind: 'user_dashboard',
				host_ref: String(target.id),
				density: 'compact',
				idempotency_key: newKey(),
			});
			router.push(`/dashboards/mine/${target.id}`);
		} catch (e) {
			setNote(plainError(e));
			setBusy(false);
		}
	};

	const canPlace = def.allowed_placements.includes('dashboard') && !def.retired;
	const sim = hasInspectorExtra(def.inspector.id);
	return (
		<WidgetInspector
			definition={def}
			result={result}
			loading={loading}
			note={note}
			onClose={onClose}
			extra={sim ? <InspectorExtra inspectorId={def.inspector.id} /> : null}
			controls={<Controls def={def} config={config} scope={scope} onChange={setConfig} />}
			actions={[
				...(canPlace
					? [{ label: 'Add to dashboard', onClick: () => void choose(), disabled: busy }]
					: []),
				{
					label: saved && !changed ? 'Saved' : 'Save to my library',
					onClick: () => void save(),
					disabled: busy || (!!saved && !changed),
				},
			]}
			footer={
				picking ? (
					<div className={styles.picker} role="list" aria-label="Your dashboards">
						{picking.map((d) => (
							<button
								key={d.id}
								type="button"
								role="listitem"
								className={styles.pickItem}
								disabled={busy}
								onClick={() => void place(d)}
							>
								{d.title}
							</button>
						))}
						<button
							type="button"
							className={styles.pickItem}
							disabled={busy}
							onClick={() => void place(null)}
						>
							+ A new dashboard, “My widgets”
						</button>
					</div>
				) : null
			}
		/>
	);
}

function Card({
	def,
	title,
	preview,
	onOpen,
}: {
	def: WidgetSummary;
	title?: string | null;
	preview: WidgetResult | 'error' | undefined;
	onOpen: () => void;
}) {
	const classes = def.value_classes.map((c) => VALUE_CLASS_TEXT[c]).join(', ');
	return (
		<div
			role="button"
			tabIndex={0}
			className={styles.card}
			onClick={onOpen}
			onKeyDown={(e) => {
				if (e.key === 'Enter' || e.key === ' ') {
					e.preventDefault();
					onOpen();
				}
			}}
			aria-label={`${title ?? def.display_name}: open`}
		>
			<h2 className={styles.cardTitle}>{title ?? def.display_name}</h2>
			<p className={styles.cardQ}>{def.business_question}</p>
			<div className={styles.mini} aria-hidden>
				{preview === undefined ? (
					<p className={styles.status}>Reading the figures…</p>
				) : preview === 'error' ? (
					<p className={styles.status}>Could not be read just now.</p>
				) : (
					<WidgetRenderer result={preview} mode="compact" />
				)}
			</div>
			{preview && preview !== 'error' ? <WidgetBasis result={preview} /> : null}
			<p className={styles.meta}>
				{PROVIDER_TEXT[def.provider.kind] ?? def.provider.kind} · {classes} · {def.owner}
			</p>
		</div>
	);
}

export function WidgetLibrary() {
	const [view, setView] = useState<'all' | 'mine'>('all');
	const [q, setQ] = useState('');
	const [cat, setCat] = useState<string | null>(null);
	const [lib, setLib] = useState<Library | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [scope, setScope] = useState<ScopeOptions | null>(null);
	const [previews, setPreviews] = useState<Record<string, WidgetResult | 'error'>>({});
	const [mine, setMine] = useState<WidgetInstance[] | null>(null);
	const [open, setOpen] = useState<{ def: WidgetSummary; instance?: WidgetInstance } | null>(
		null,
	);
	const asked = useRef(new Set<string>());

	useEffect(() => {
		const t = setTimeout(() => {
			const p = new URLSearchParams({
				q,
				page_size: '50',
				...(cat ? { category: cat } : {}),
			});
			getJson<Library>(`${API}/definitions?${p}`)
				.then((l) => {
					setLib(l);
					setError(null);
				})
				.catch((e: Error) => setError(plainError(e)));
		}, 220);
		return () => clearTimeout(t);
	}, [q, cat]);
	useEffect(() => {
		getJson<ScopeOptions>(`${API}/scope-options`)
			.then(setScope)
			.catch(() => setScope({ entities: [], units: [] }));
	}, []);
	const loadMine = useCallback(() => {
		getJson<{ instances: WidgetInstance[] }>(`${API}/instances`)
			.then((x) => setMine(x.instances))
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(() => {
		if (view === 'mine') loadMine();
	}, [view, loadMine]);

	// small live previews, two at a time (each is a real, scoped result)
	useEffect(() => {
		const todo: { key: string; run: () => Promise<WidgetResult> }[] = [];
		if (view === 'all')
			for (const d of lib?.definitions ?? []) {
				if (asked.current.has(d.logical_id)) continue;
				asked.current.add(d.logical_id);
				todo.push({
					key: d.logical_id,
					run: () =>
						sendJson<WidgetResult>(`${API}/preview`, 'POST', {
							logical_id: d.logical_id,
							config: {},
						}),
				});
			}
		else
			for (const i of mine ?? []) {
				const k = `i:${i.instance_id}:${i.version}`;
				if (asked.current.has(k)) continue;
				asked.current.add(k);
				todo.push({
					key: k,
					run: () => getJson<WidgetResult>(`${API}/instances/${i.instance_id}/result`),
				});
			}
		let alive = true;
		const asking = asked.current;
		const worker = async () => {
			for (let job = todo.shift(); job && alive; job = todo.shift()) {
				const k = job.key;
				try {
					const r = await job.run();
					if (alive) setPreviews((m) => ({ ...m, [k]: r }));
				} catch {
					if (alive) setPreviews((m) => ({ ...m, [k]: 'error' }));
				}
			}
		};
		void worker();
		void worker();
		return () => {
			alive = false;
			// unfinished jobs are asked again next time
			for (const j of todo) asking.delete(j.key);
		};
	}, [lib, mine, view]);

	const defs = useMemo(() => lib?.definitions ?? [], [lib]);
	const byId = useMemo(() => new Map(defs.map((d) => [d.logical_id, d])), [defs]);
	const cats = Object.entries(lib?.categories ?? {});
	const needle = q.trim().toLowerCase();
	const shownMine = (mine ?? []).filter((i) => {
		const d = byId.get(i.logical_id);
		return (
			(!cat || d?.category === cat) &&
			(!needle ||
				`${i.title ?? ''} ${i.display_name ?? ''} ${d?.business_question ?? ''}`
					.toLowerCase()
					.includes(needle))
		);
	});

	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<header className={styles.head}>
					<p className={styles.eyebrow}>Analyse</p>
					<h1 className={styles.h1}>Widget library</h1>
					<p className={styles.lead}>
						Governed finance widgets, read in your own scope. Save one with your
						filters, or add it to one of your dashboards.
					</p>
				</header>
				<div className={styles.bar} role="search">
					<label className={styles.search}>
						<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden fill="none">
							<circle cx="7" cy="7" r="5" stroke="currentColor" strokeWidth="1.5" />
							<path d="m11 11 3 3" stroke="currentColor" strokeWidth="1.5" />
						</svg>
						<input
							type="search"
							value={q}
							onChange={(e) => setQ(e.target.value)}
							placeholder="Search by question, figure or name"
							aria-label="Search widgets"
						/>
					</label>
					<span className={styles.seg} role="group" aria-label="Show">
						<button
							type="button"
							aria-pressed={view === 'all'}
							onClick={() => setView('all')}
						>
							All widgets
						</button>
						<button
							type="button"
							aria-pressed={view === 'mine'}
							onClick={() => setView('mine')}
						>
							My widgets
						</button>
					</span>
					<div className={styles.cats} role="group" aria-label="Category">
						<button
							type="button"
							className={styles.cat}
							aria-pressed={cat === null}
							onClick={() => setCat(null)}
						>
							All categories
						</button>
						{cats.map(([c, n]) => (
							<button
								key={c}
								type="button"
								className={styles.cat}
								aria-pressed={cat === c}
								onClick={() => setCat(cat === c ? null : c)}
							>
								{CATEGORY_TEXT[c] ?? c} · {n}
							</button>
						))}
					</div>
					<span className={styles.count}>
						{view === 'all'
							? lib
								? `${lib.total} widget${lib.total === 1 ? '' : 's'}`
								: ''
							: mine
								? `${shownMine.length} saved`
								: ''}
					</span>
				</div>
				<div className={styles.results}>
					{error ? (
						<p className={styles.empty}>{error}</p>
					) : view === 'all' ? (
						!lib ? (
							<p className={styles.empty}>Reading the library…</p>
						) : defs.length === 0 ? (
							<p className={styles.empty}>
								{q || cat
									? 'No widget answers that yet. Try other words.'
									: 'No widget is open to you yet: finance widgets need an FP&A role and data scope from your administrator.'}
							</p>
						) : (
							<div className={styles.grid}>
								{defs.map((d) => (
									<Card
										key={d.logical_id}
										def={d}
										preview={previews[d.logical_id]}
										onOpen={() => setOpen({ def: d })}
									/>
								))}
							</div>
						)
					) : !mine ? (
						<p className={styles.empty}>Reading your widgets…</p>
					) : shownMine.length === 0 ? (
						<p className={styles.empty}>
							Nothing saved yet. Open a widget and choose “Save to my library”.
						</p>
					) : (
						<div className={styles.grid}>
							{shownMine.map((i) => {
								const d = byId.get(i.logical_id);
								if (!d) return null;
								return (
									<Card
										key={i.instance_id}
										def={d}
										title={i.title ?? i.display_name}
										preview={previews[`i:${i.instance_id}:${i.version}`]}
										onOpen={() => setOpen({ def: d, instance: i })}
									/>
								);
							})}
						</div>
					)}
				</div>
			</div>
			{open ? (
				<WidgetPreview
					def={open.def}
					instance={open.instance}
					scope={scope}
					onClose={() => setOpen(null)}
					onSaved={view === 'mine' ? loadMine : undefined}
				/>
			) : null}
		</div>
	);
}
