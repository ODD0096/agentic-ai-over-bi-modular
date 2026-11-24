'use client';

/* A dashboard a person makes themselves, from the tiles of their organisation's pack and from tiles the AI writes for
   a question. The API keeps it (per person, shareable in the organisation), runs every tile on the organisation's own
   database and returns the rows; this page draws them exactly like the curated dashboards, with their sources. Only
   the owner sees the editing controls; every change is confirmed by the API before it stays on screen. */

import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { fmtDate } from './charts';
import {
	TileCard,
	fq,
	getJson,
	sendJson,
	type Dataset,
	type Glossary,
	type Target,
	type Tile,
} from './tiles';
import { WidgetPicker } from '@/components/widgets/WidgetPicker';
import { WidgetTileInspector } from '@/components/widgets/WidgetTileInspector';
import { AnalyseModal, scopeLine } from './PackAnalysis';
import { DashboardGrid, compact, readingOrder, type Box, type Layout } from './DashboardGrid';
import styles from './packs.module.css';
import { plainError } from '@/lib/failText';

export type CustomSummary = {
	id: number;
	title: string;
	shared: boolean;
	mine: boolean;
	owner_name: string | null;
	tiles: {
		key: string;
		source: 'pack' | 'ai' | 'forecast' | 'chat' | 'widget';
		title: string | null;
	}[];
	updated_at: string | null;
};

type Rendered = Omit<CustomSummary, 'tiles'> & {
	period: string;
	period_label: string;
	windows: Record<string, string>;
	tiles: Tile[];
	glossary: Glossary[];
	targets: Target[];
	dataset: Dataset;
};

type Library = {
	dashboards: {
		id: string;
		title: string;
		tiles: { tile_id: string; type: Tile['type']; title: string; subtitle?: string | null }[];
	}[];
};

type PackDash = { tiles: Tile[]; glossary: Glossary[]; targets: Target[] };

/** The predictions with an approved forecast, and the widget kinds a forecast tile can take. */
type ForecastTiles = {
	kinds: Record<string, string>;
	forecasts: {
		spec_id: number;
		name: string;
		unit: string | null;
		horizon: number | null;
		business_unit: string | null;
	}[];
};
export type ForecastRef = { spec_id: number; kind: string; horizon: number; title: string };
type ForecastPreview = { kind: string; kind_label: string; data: NonNullable<Tile['forecast']> };

const FORECASTS = '__forecasts';

const base = (id: string) => `/api/packs/custom-dashboards/${encodeURIComponent(id)}`;

// ---------------------------------------------------------------- dialogs (in-app, never window.prompt/confirm)

function Dialog({
	label,
	onClose,
	wide,
	children,
}: {
	label: string;
	onClose: () => void;
	wide?: boolean;
	children: ReactNode;
}) {
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [onClose]);
	return (
		<div className={styles.overlay} onClick={onClose}>
			<div
				role="dialog"
				aria-modal="true"
				aria-label={label}
				className={wide ? `${styles.dialog} ${styles.dialogWide}` : styles.dialog}
				onClick={(e) => e.stopPropagation()}
			>
				{children}
			</div>
		</div>
	);
}

export function NameDialog({
	heading,
	action,
	initial,
	onCancel,
	onSubmit,
}: {
	heading: string;
	action: string;
	initial: string;
	onCancel: () => void;
	onSubmit: (title: string) => Promise<void>;
}) {
	const [title, setTitle] = useState(initial);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const submit = async (e: FormEvent) => {
		e.preventDefault();
		if (!title.trim() || busy) return;
		setBusy(true);
		setError(null);
		try {
			await onSubmit(title.trim());
		} catch (err) {
			setError((err as Error).message);
			setBusy(false);
		}
	};
	return (
		<Dialog label={heading} onClose={onCancel}>
			<form onSubmit={submit} className={styles.dialogForm}>
				<h2 className={styles.dialogTitle}>{heading}</h2>
				<label className={styles.fieldLabel} htmlFor="dashboard-name">
					Name
				</label>
				<input
					id="dashboard-name"
					className={styles.input}
					value={title}
					maxLength={80}
					onChange={(e) => setTitle(e.target.value)}
					placeholder="e.g. My weekly review"
					autoFocus
				/>
				{error && <p className={styles.error}>{error}</p>}
				<div className={styles.dialogActions}>
					<button type="button" className={styles.btn} onClick={onCancel}>
						Cancel
					</button>
					<button
						type="submit"
						className={styles.btnDark}
						disabled={!title.trim() || busy}
					>
						{busy ? 'Saving…' : action}
					</button>
				</div>
			</form>
		</Dialog>
	);
}

function ConfirmDelete({
	title,
	shared,
	onCancel,
	onConfirm,
}: {
	title: string;
	shared: boolean;
	onCancel: () => void;
	onConfirm: () => Promise<void>;
}) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	return (
		<Dialog label="Delete dashboard" onClose={onCancel}>
			<div className={styles.dialogForm}>
				<h2 className={styles.dialogTitle}>Delete “{title}”?</h2>
				<p className={styles.dialogText}>
					The dashboard and its tiles are removed for good.
					{shared ? ' The people you shared it with lose it too.' : ''} The curated
					dashboards and their figures are not touched.
				</p>
				{error && <p className={styles.error}>{error}</p>}
				<div className={styles.dialogActions}>
					<button type="button" className={styles.btn} onClick={onCancel} autoFocus>
						Cancel
					</button>
					<button
						type="button"
						className={styles.btnDanger}
						disabled={busy}
						onClick={async () => {
							setBusy(true);
							try {
								await onConfirm();
							} catch (err) {
								setError((err as Error).message);
								setBusy(false);
							}
						}}
					>
						{busy ? 'Deleting…' : 'Delete dashboard'}
					</button>
				</div>
			</div>
		</Dialog>
	);
}

/** The organisation's tiles, grouped by dashboard, each with a live preview for the chosen period and filter. */
/** The Forecasts group of the library: pick a prediction with an approved forecast, the widget and the horizon, and
    see the tile with the latest approved forecast before it is added. */
function ForecastPicker({
	onAdd,
	onError,
}: {
	onAdd: (ref: ForecastRef) => Promise<void>;
	onError: (msg: string | null) => void;
}) {
	const [lib, setLib] = useState<ForecastTiles | null>(null);
	const [failed, setFailed] = useState<string | null>(null);
	const [specId, setSpecId] = useState<number | null>(null);
	const [kind, setKind] = useState('kpi');
	const [horizon, setHorizon] = useState(12);
	// the preview with the choice it answers: while that differs from the current choice, the preview is loading
	const [shown, setShown] = useState<{ key: string; value: ForecastPreview | string } | null>(
		null,
	);
	const [added, setAdded] = useState<string[]>([]);
	const [busy, setBusy] = useState(false);

	useEffect(() => {
		getJson<ForecastTiles>('/api/predict/insights/forecast-tiles')
			.then((l) => {
				setLib(l);
				const kinds = Object.keys(l.kinds);
				if (kinds.length && !kinds.includes('kpi')) setKind(kinds[0]);
			})
			.catch((e: Error) => setFailed(plainError(e)));
	}, []);

	const spec = lib?.forecasts.find((f) => f.spec_id === specId);
	const maxH = Math.max(1, spec?.horizon ?? 12);
	const h = Math.min(horizon, maxH);

	const ref = `${specId}/${kind}/${h}`;
	useEffect(() => {
		if (specId === null) return;
		let live = true;
		const key = `${specId}/${kind}/${h}`;
		getJson<ForecastPreview>(
			`/api/packs/forecast-preview?${new URLSearchParams({ spec_id: String(specId), kind, horizon: String(h) })}`,
		)
			.then((p) => live && setShown({ key, value: p }))
			.catch((e: Error) => live && setShown({ key, value: e.message }));
		return () => {
			live = false;
		};
	}, [specId, kind, h]);
	const preview = shown && shown.key === ref ? shown.value : null;

	if (failed) return <p className={styles.error}>{failed}</p>;
	if (!lib) return <div className={styles.skeleton} style={{ height: 120 }} />;
	if (!lib.forecasts.length)
		return (
			<p className={styles.dialogText}>
				No prediction has an approved forecast yet. Once a forecast is approved on the
				Forecasts page, it can be added here.
			</p>
		);
	return (
		<div className={styles.libLayout}>
			<div className={styles.libSide}>
				<ul className={styles.libList} aria-label="Predictions">
					{lib.forecasts.map((f) => (
						<li key={f.spec_id}>
							<button
								type="button"
								className={
									specId === f.spec_id
										? `${styles.libItem} ${styles.libItemOn}`
										: styles.libItem
								}
								aria-pressed={specId === f.spec_id}
								onClick={() => {
									setSpecId(f.spec_id);
									setHorizon(Math.max(1, f.horizon ?? 12));
								}}
							>
								<b>{f.name}</b>
								<span>
									{[
										f.unit,
										f.business_unit,
										f.horizon ? `${f.horizon} months` : null,
									]
										.filter(Boolean)
										.join(' · ')}
								</span>
							</button>
						</li>
					))}
				</ul>
			</div>
			<div className={styles.libPreview} aria-live="polite">
				{specId === null ? (
					<p className={styles.dialogText}>
						Pick a prediction to see its approved forecast as a tile.
					</p>
				) : (
					<>
						<div className={styles.fieldRow}>
							<label className={styles.fieldLabel} htmlFor="forecast-kind">
								Widget
							</label>
							<select
								id="forecast-kind"
								className={styles.select}
								value={kind}
								onChange={(e) => setKind(e.target.value)}
							>
								{Object.entries(lib.kinds).map(([k, label]) => (
									<option key={k} value={k}>
										{label}
									</option>
								))}
							</select>
						</div>
						<div className={styles.fieldRow}>
							<label className={styles.fieldLabel} htmlFor="forecast-horizon">
								Months ahead
							</label>
							<select
								id="forecast-horizon"
								className={styles.select}
								value={h}
								onChange={(e) => setHorizon(Number(e.target.value))}
							>
								{Array.from({ length: maxH }, (_, i) => i + 1).map((n) => (
									<option key={n} value={n}>
										{n}
									</option>
								))}
							</select>
						</div>
						{preview === null && (
							<div className={styles.skeleton} style={{ height: 200 }} />
						)}
						{typeof preview === 'string' && <p className={styles.error}>{preview}</p>}
						{preview && typeof preview !== 'string' && (
							<TileCard
								tile={{
									id: 'forecast-preview',
									type: 'forecast',
									source: 'forecast',
									kind,
									spec_id: specId,
									horizon: h,
									title: spec?.name ?? preview.data.name,
									forecast: preview.data,
									sources: [],
									rows: [],
								}}
								glossary={[]}
								targets={[]}
								className={styles.previewCard}
							/>
						)}
						<div className={styles.dialogActions}>
							<button
								type="button"
								className={styles.btnDark}
								disabled={busy || !preview || typeof preview === 'string'}
								onClick={async () => {
									setBusy(true);
									onError(null);
									try {
										await onAdd({
											spec_id: specId,
											kind,
											horizon: h,
											title: spec?.name ?? '',
										});
										setAdded((a) => [...a, ref]);
									} catch (e) {
										onError((e as Error).message);
									}
									setBusy(false);
								}}
							>
								{busy
									? 'Adding…'
									: added.includes(ref)
										? 'Add it again'
										: 'Add to dashboard'}
							</button>
						</div>
					</>
				)}
			</div>
		</div>
	);
}

function LibraryDialog({
	period,
	filters,
	onAdd,
	onAddForecast,
	onClose,
}: {
	period: string;
	filters: string;
	onAdd: (dashboardId: string, tileId: string) => Promise<void>;
	onAddForecast: (ref: ForecastRef) => Promise<void>;
	onClose: () => void;
}) {
	const [lib, setLib] = useState<Library | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [group, setGroup] = useState<string | null>(null);
	const [picked, setPicked] = useState<string | null>(null);
	const [previews, setPreviews] = useState<Record<string, PackDash | string>>({});
	const [added, setAdded] = useState<string[]>([]);
	const [busy, setBusy] = useState(false);
	const asked = useRef(new Set<string>());

	useEffect(() => {
		getJson<Library>('/api/packs/tile-library')
			.then((l) => {
				setLib(l);
				setGroup(l.dashboards[0]?.id ?? null);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);

	const [forecastAdded, setForecastAdded] = useState(false);
	useEffect(() => {
		if (!group || group === FORECASTS || asked.current.has(group)) return;
		asked.current.add(group);
		getJson<PackDash>(
			`/api/packs/dashboards/${encodeURIComponent(group)}?${new URLSearchParams({ period, ...fq(filters) })}`,
		)
			.then((d) => setPreviews((p) => ({ ...p, [group]: d })))
			.catch((e: Error) => setPreviews((p) => ({ ...p, [group]: e.message })));
	}, [group, period, filters]);

	const current = lib?.dashboards.find((d) => d.id === group);
	const preview = group ? previews[group] : undefined;
	const tile =
		preview && typeof preview !== 'string'
			? preview.tiles.find((t) => t.id === picked)
			: undefined;
	const meta = current?.tiles.find((t) => t.tile_id === picked);
	const ref = `${group}/${picked}`;

	return (
		<Dialog label="Add a tile from the library" onClose={onClose} wide>
			<div className={styles.dialogForm}>
				<p className={styles.dialogEyebrow}>
					Tile library · your organisation’s dashboards
				</p>
				<h2 className={styles.dialogTitle}>Add a tile</h2>
				{error && <p className={styles.error}>{error}</p>}
				{!lib && !error && <div className={styles.skeleton} style={{ height: 120 }} />}
				{lib && (
					<select
						className={styles.select}
						aria-label="Dashboard"
						value={group ?? ''}
						onChange={(e) => {
							setGroup(e.target.value);
							setPicked(null);
						}}
					>
						{lib.dashboards.map((d) => (
							<option key={d.id} value={d.id}>
								{d.title}
							</option>
						))}
						<option value={FORECASTS}>Forecasts</option>
					</select>
				)}
				{lib && group === FORECASTS && (
					<ForecastPicker
						onError={setError}
						onAdd={async (ref) => {
							await onAddForecast(ref);
							setForecastAdded(true);
						}}
					/>
				)}
				{lib && group !== FORECASTS && (
					<div className={styles.libLayout}>
						<div className={styles.libSide}>
							<ul className={styles.libList} aria-label="Tiles">
								{current?.tiles.map((t) => (
									<li key={t.tile_id}>
										<button
											type="button"
											className={
												picked === t.tile_id
													? `${styles.libItem} ${styles.libItemOn}`
													: styles.libItem
											}
											aria-pressed={picked === t.tile_id}
											onClick={() => setPicked(t.tile_id)}
										>
											<b>{t.title}</b>
											<span>
												{t.type}
												{added.includes(`${group}/${t.tile_id}`)
													? ' · added'
													: ''}
											</span>
										</button>
									</li>
								))}
							</ul>
						</div>
						<div className={styles.libPreview} aria-live="polite">
							{!picked && (
								<p className={styles.dialogText}>
									Pick a tile to see it with this period’s figures.
								</p>
							)}
							{picked && typeof preview === 'string' && (
								<p className={styles.error}>{preview}</p>
							)}
							{picked && !preview && (
								<div className={styles.skeleton} style={{ height: 200 }} />
							)}
							{picked && preview && typeof preview !== 'string' && tile && (
								<TileCard
									tile={{ ...tile, title: tile.title ?? meta?.title }}
									glossary={preview.glossary}
									targets={preview.targets}
									className={styles.previewCard}
								/>
							)}
							{picked && (
								<div className={styles.dialogActions}>
									<button
										type="button"
										className={styles.btnDark}
										disabled={busy}
										onClick={async () => {
											setBusy(true);
											setError(null);
											try {
												await onAdd(group!, picked);
												setAdded((a) => [...a, ref]);
											} catch (e) {
												setError((e as Error).message);
											}
											setBusy(false);
										}}
									>
										{busy
											? 'Adding…'
											: added.includes(ref)
												? 'Add it again'
												: 'Add to dashboard'}
									</button>
								</div>
							)}
						</div>
					</div>
				)}
				<div className={styles.dialogActions}>
					<button type="button" className={styles.btn} onClick={onClose}>
						{added.length || forecastAdded ? 'Done' : 'Close'}
					</button>
				</div>
			</div>
		</Dialog>
	);
}

/** Where new AI tiles come from now: the person's own chat (ADR-14). */
function AiDialog({ onClose }: { onClose: () => void }) {
	const router = useRouter();
	// ADR-14 (product owner): an AI writes a new database query only for a question asked in chat, so new AI tiles
	// are no longer written here. AI tiles already on a dashboard keep running their saved, checked query.
	return (
		<Dialog label="New AI tiles come from chat" onClose={onClose}>
			<div className={styles.dialogForm}>
				<p className={styles.dialogEyebrow}>AI tile · on your organisation’s own data</p>
				<h2 className={styles.dialogTitle}>Ask it in chat</h2>
				<p className={styles.dialogText}>
					A new query on your data is only written for a question you ask in chat. Ask
					your question there; this dashboard keeps its existing tiles, and you can add
					more from the library.
				</p>
				<div className={styles.dialogActions}>
					<button type="button" className={styles.btn} onClick={onClose}>
						Close
					</button>
					<button
						type="button"
						className={styles.btnAi}
						onClick={() => router.push('/chat')}
					>
						✦ Open chat
					</button>
				</div>
			</div>
		</Dialog>
	);
}

// ---------------------------------------------------------------- the dashboard

export function CustomDashboard({
	id,
	period,
	filters,
	controls,
	onListChange,
}: {
	id: string;
	period: string;
	filters: string;
	controls: ReactNode;
	onListChange: () => void;
}) {
	const router = useRouter();
	const params = useSearchParams();
	const [dash, setDash] = useState<Rendered | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [actionError, setActionError] = useState<string | null>(null);
	const [version, setVersion] = useState(0);
	const [loadedKey, setLoadedKey] = useState('');
	const [editing, setEditing] = useState(params.get('edit') === '1');
	const [dialog, setDialog] = useState<'rename' | 'delete' | 'library' | 'widgets' | 'ai' | null>(
		null,
	);
	const [analysing, setAnalysing] = useState<Tile | null>(null);
	// a widget tile opens the widget inspector (its own result and evidence), not the tile analysis
	const [inspecting, setInspecting] = useState<Tile | null>(null);
	const want = `${id}|${period}|${filters}|${version}`;

	useEffect(() => {
		let live = true;
		getJson<Rendered>(`${base(id)}?${new URLSearchParams({ period, ...fq(filters) })}`)
			.then((d) => {
				if (!live) return;
				setDash(d);
				setError(null);
				setLoadedKey(`${id}|${period}|${filters}|${version}`);
			})
			.catch((e: Error) => live && setError(plainError(e)));
		return () => {
			live = false;
		};
	}, [id, period, filters, version]);

	const reload = useCallback(() => setVersion((v) => v + 1), []);
	const close = useCallback(() => setDialog(null), []);
	const mine = !!dash?.mine;
	const loading = loadedKey !== want && !error;

	const act = async (fn: () => Promise<unknown>, rollback = true) => {
		setActionError(null);
		try {
			await fn();
		} catch (e) {
			setActionError((e as Error).message);
			if (rollback) reload();
		}
	};

	const layoutOf = (tiles: Tile[]): Layout =>
		Object.fromEntries(
			tiles.filter((t) => t.key && t.layout).map((t) => [t.key!, t.layout as Box]),
		);

	/** Save the places of the tiles on the grid (the API checks them and keeps them per tile). */
	const saveLayout = (layout: Layout) => {
		if (!dash) return;
		const tiles = dash.tiles.map((t) =>
			t.key && layout[t.key] ? { ...t, layout: layout[t.key] } : t,
		);
		setDash({ ...dash, tiles });
		void act(() => sendJson(base(id), 'PATCH', { layout }));
	};

	/** Swap a tile's place with the one before or after it in reading order (the keyboard-free way to move). */
	const move = (key: string, by: -1 | 1) => {
		if (!dash) return;
		const layout = layoutOf(dash.tiles);
		const order = readingOrder(layout, Object.keys(layout));
		const i = order.indexOf(key);
		const other = order[i + by];
		if (i < 0 || !other) return;
		const a = layout[key];
		const b = layout[other];
		saveLayout(
			compact({
				...layout,
				[key]: { ...b, w: a.w, h: a.h, x: Math.min(b.x, 12 - a.w) },
				[other]: { ...a, w: b.w, h: b.h, x: Math.min(a.x, 12 - b.w) },
			}),
		);
	};

	const removeTile = (key: string) => {
		if (!dash) return;
		setDash({ ...dash, tiles: dash.tiles.filter((t) => t.key !== key) });
		void act(() => sendJson(`${base(id)}/tiles/${encodeURIComponent(key)}`, 'DELETE'));
	};

	const toggleShare = () => {
		if (!dash) return;
		const shared = !dash.shared;
		setDash({ ...dash, shared });
		void act(async () => {
			await sendJson(base(id), 'PATCH', { shared });
			onListChange();
		});
	};

	const qs = new URLSearchParams({ period, ...fq(filters) }).toString();

	return (
		<>
			{inspecting && (
				<WidgetTileInspector tile={inspecting} onClose={() => setInspecting(null)} />
			)}
			{analysing && dash && (
				<AnalyseModal
					dashId={`mine:${id}`}
					tile={analysing}
					kpis={dash.tiles.find((x) => x.type === 'kpis' && x.rows.length > 0)}
					targets={dash.targets}
					glossary={dash.glossary}
					period={period}
					filters={filters}
					scope={scopeLine(
						dash.title,
						Object.values(fq(filters))
							.filter((v) => v !== 'all')
							.join(', '),
						dash.windows,
					)}
					onClose={() => setAnalysing(null)}
				/>
			)}
			<div className={styles.top}>
				<div className={styles.titleBlock}>
					<h1 className={styles.h1}>{dash?.title ?? 'Your dashboard'}</h1>
					{dash && (
						<p className={styles.subline}>
							{dash.mine
								? dash.shared
									? 'Your dashboard · shared with everyone in your organisation'
									: 'Your dashboard · only you see it'
								: `Shared by ${dash.owner_name ?? 'a colleague'} · read only`}
						</p>
					)}
					{dash?.windows?.cur_start && (
						<span className={styles.window}>
							{fmtDate(dash.windows.cur_start)} – {fmtDate(dash.windows.cur_end)}{' '}
							against {fmtDate(dash.windows.prev_start)} –{' '}
							{fmtDate(dash.windows.prev_end)}
						</span>
					)}
				</div>
				{controls}
			</div>

			{mine && dash && (
				<div className={styles.editBar} role="toolbar" aria-label="Edit this dashboard">
					{editing ? (
						<>
							<button
								type="button"
								className={styles.btnDark}
								onClick={() => setDialog('widgets')}
							>
								+ Add a widget
							</button>
							<button
								type="button"
								className={styles.btn}
								onClick={() => setDialog('library')}
							>
								+ Add from library
							</button>
							<button
								type="button"
								className={styles.btnAi}
								onClick={() => setDialog('ai')}
							>
								✦ Ask in chat
							</button>
							<button
								type="button"
								className={styles.btn}
								onClick={() => setDialog('rename')}
							>
								Rename
							</button>
							<button
								type="button"
								role="switch"
								aria-checked={dash.shared}
								className={styles.switch}
								onClick={toggleShare}
							>
								<i aria-hidden="true" />
								Share with my organisation
							</button>
							<button
								type="button"
								className={styles.btnDangerGhost}
								onClick={() => setDialog('delete')}
							>
								Delete
							</button>
							<button
								type="button"
								className={styles.btn}
								onClick={() => setEditing(false)}
							>
								Done
							</button>
						</>
					) : (
						<button
							type="button"
							className={styles.btn}
							onClick={() => setEditing(true)}
						>
							Edit dashboard
						</button>
					)}
				</div>
			)}

			{error && <p className={styles.error}>{error}</p>}
			{actionError && <p className={styles.error}>{actionError}</p>}
			{!dash && !error && (
				<div className={styles.grid}>
					{[0, 1, 2].map((i) => (
						<div key={i} className={styles.skeleton} />
					))}
				</div>
			)}
			{dash && (
				<div
					style={{ opacity: loading ? 0.55 : 1, transition: 'opacity 0.15s' }}
					aria-busy={loading}
				>
					{dash.tiles.length === 0 ? (
						<div className={styles.emptyCard}>
							<h2 className={styles.cardTitle}>This dashboard has no tiles yet</h2>
							<p className={styles.dialogText}>
								{mine
									? 'Add a widget (approved forecasts included), a tile from your organisation’s dashboards, or ask the AI to write one for a question.'
									: 'Its owner has not added any tiles yet.'}
							</p>
							{mine && (
								<div
									className={styles.dialogActions}
									style={{ justifyContent: 'flex-start' }}
								>
									<button
										type="button"
										className={styles.btnDark}
										onClick={() => {
											setEditing(true);
											setDialog('widgets');
										}}
									>
										+ Add a widget
									</button>
									<button
										type="button"
										className={styles.btn}
										onClick={() => {
											setEditing(true);
											setDialog('library');
										}}
									>
										+ Add from library
									</button>
									<button
										type="button"
										className={styles.btnAi}
										onClick={() => {
											setEditing(true);
											setDialog('ai');
										}}
									>
										✦ Ask in chat
									</button>
								</div>
							)}
						</div>
					) : (
						<GridOf
							tiles={dash.tiles}
							editing={editing && mine}
							layout={layoutOf(dash.tiles)}
							onLayout={saveLayout}
							render={(t, handle, first, last) => (
								<TileCard
									key={t.key}
									tile={t}
									glossary={dash.glossary}
									targets={dash.targets}
									className={editing && mine ? styles.cardEditing : undefined}
									onAnalyse={
										editing
											? undefined
											: () =>
													t.source === 'widget'
														? setInspecting(t)
														: setAnalysing(t)
									}
									toolbar={
										editing && mine ? (
											<div className={styles.tileTools}>
												{handle}
												<button
													type="button"
													className={styles.toolBtn}
													aria-label={`Move ${t.title} up`}
													title="Swap with the tile before it"
													disabled={first}
													onClick={() => move(t.key!, -1)}
												>
													↑
												</button>
												<button
													type="button"
													className={styles.toolBtn}
													aria-label={`Move ${t.title} down`}
													title="Swap with the tile after it"
													disabled={last}
													onClick={() => move(t.key!, 1)}
												>
													↓
												</button>
												<button
													type="button"
													className={styles.toolBtn}
													aria-label={`Remove ${t.title}`}
													title="Remove from this dashboard"
													onClick={() => removeTile(t.key!)}
												>
													✕
												</button>
											</div>
										) : undefined
									}
								/>
							)}
						/>
					)}
					{(dash.glossary.length > 0 || dash.dataset) && (
						<details className={styles.method}>
							<summary>Definitions and sources</summary>
							<div className={styles.methodGrid}>
								{dash.glossary.map((g) => (
									<div
										key={`${g.metric_id}-${g.version}`}
										className={styles.methodItem}
									>
										<b>
											{g.metric_name}{' '}
											<span
												className={`${styles.status} ${styles[`status_${g.status}`] ?? ''}`}
											>
												{g.status}
											</span>
										</b>
										{g.numerator && (
											<span>
												{g.numerator}
												{g.denominator ? ` ÷ ${g.denominator}` : ''}
											</span>
										)}
										<span>
											Unit {g.unit} · grain {g.grain} · v{g.version} · owner{' '}
											{g.owner}
										</span>
									</div>
								))}
							</div>
							{dash.dataset && (
								<p className={styles.dataset}>
									{dash.dataset.label} · dataset {dash.dataset.demo_version} ·
									seed {dash.dataset.generator_seed} · profile{' '}
									{dash.dataset.scale_profile}
								</p>
							)}
						</details>
					)}
				</div>
			)}

			{dialog === 'rename' && dash && (
				<NameDialog
					heading="Rename dashboard"
					action="Save name"
					initial={dash.title}
					onCancel={close}
					onSubmit={async (title) => {
						await sendJson(base(id), 'PATCH', { title });
						setDash((d) => (d ? { ...d, title } : d));
						onListChange();
						close();
					}}
				/>
			)}
			{dialog === 'delete' && dash && (
				<ConfirmDelete
					title={dash.title}
					shared={dash.shared}
					onCancel={close}
					onConfirm={async () => {
						await sendJson(base(id), 'DELETE');
						onListChange();
						router.push(`/dashboards?${qs}`);
					}}
				/>
			)}
			{dialog === 'library' && (
				<LibraryDialog
					period={period}
					filters={filters}
					onClose={close}
					onAddForecast={async (ref) => {
						await sendJson(`${base(id)}/tiles`, 'POST', { source: 'forecast', ...ref });
						reload();
					}}
					onAdd={async (dashboard_id, tile_id) => {
						await sendJson(`${base(id)}/tiles`, 'POST', {
							source: 'pack',
							dashboard_id,
							tile_id,
						});
						reload();
					}}
				/>
			)}
			{dialog === 'widgets' && (
				<Dialog label="Add a widget from the widget library" onClose={close} wide>
					<WidgetPicker
						dashboardId={id}
						onDashboard={(dash?.tiles ?? []).map((t) => t.title ?? '').filter(Boolean)}
						onAdded={reload}
						onClose={close}
					/>
				</Dialog>
			)}
			{dialog === 'ai' && <AiDialog onClose={close} />}
		</>
	);
}

/** The tiles on the grid, each drawn by `render` with its move/resize handle and whether it is first or last. */
function GridOf({
	tiles,
	layout,
	editing,
	onLayout,
	render,
}: {
	tiles: Tile[];
	layout: Layout;
	editing: boolean;
	onLayout: (layout: Layout) => void;
	render: (tile: Tile, handle: ReactNode, first: boolean, last: boolean) => ReactNode;
}) {
	const order = readingOrder(layout, Object.keys(layout));
	return (
		<DashboardGrid
			label="Dashboard tiles"
			layout={layout}
			editing={editing}
			onLayout={onLayout}
			items={tiles
				.filter((t) => t.key && t.layout)
				.map((t) => ({
					key: t.key!,
					title: t.title ?? 'tile',
					render: (handle: ReactNode) =>
						render(t, handle, order[0] === t.key, order[order.length - 1] === t.key),
				}))}
		/>
	);
}
