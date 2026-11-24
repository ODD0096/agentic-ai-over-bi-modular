'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useRouter } from 'next/navigation';
import { mergeStatements } from '@openuidev/react-lang';
import { OpenUIPage, type ToolMap } from '@/components/openui/OpenUIPage';
import { streamOpenUI, type StreamEvent } from '@/lib/openui/stream';
import styles from './eclRisk.module.css';
import { History, Proposal, versionsApi, type Version } from './DashboardVersions';
import { failText, plainError } from '@/lib/failText';

export type CustomDash = {
	id: number;
	name: string;
	prompt: string;
	source: string;
	updated_at?: string;
};
export type Filters = { region: string; product: string; period: string };

const EXAMPLES = [
	'Concentration: ECL by country and by sector, with the largest stage 3 exposures',
	'Stage migration watch: stage 2 and 3 share over time and migrations by product, in tabs',
	'Executive one-pager: key figures with their change, ECL trend against baseline and ECL by product',
];

/** The tool every dashboard page reads through: one ECL dataset for the current filters. */
export function useEclTools(): ToolMap {
	const cache = useRef(new Map<string, Promise<Record<string, Record<string, unknown>[]>>>());
	return useMemo<ToolMap>(
		() => ({
			ecl_dataset: async (args) => {
				const f = (k: string, d: string) =>
					args[k] == null || args[k] === '' ? d : String(args[k]);
				const q = new URLSearchParams({
					region: f('region', 'all'),
					product: f('product', 'all'),
					period: f('period', 'qtd'),
				}).toString();
				if (!cache.current.has(q)) {
					cache.current.set(
						q,
						fetch(`/api/ecl-dashboard/datasets?${q}`).then((r) => {
							if (!r.ok) throw new Error(`datasets ${r.status}`);
							return r.json();
						}),
					);
				}
				const all = await cache.current.get(q)!;
				return { rows: all[String(args.name)] ?? [] };
			},
		}),
		[],
	);
}

const stateOf = (f: Filters) => ({ $region: f.region, $product: f.product, $period: f.period });

async function send<T>(url: string, method: string): Promise<T> {
	const res = await fetch(url, { method });
	if (!res.ok) throw new Error(failText(res.status));
	return res.json() as Promise<T>;
}

/** Run one composition stream and expose its live source. */
function useComposition() {
	const [live, setLive] = useState<{ source: string; note: string | null } | null>(null);
	const run = useCallback(
		async (
			body: Record<string, unknown>,
			base: string | null,
			onDone: (e: Extract<StreamEvent, { t: 'done' }>) => void,
			onError: (m: string) => void,
		) => {
			let text = '';
			setLive({ source: base ?? '', note: null });
			await streamOpenUI(body, (e) => {
				if (e.t === 'chunk') {
					text += e.d;
					// edit mode streams a patch: show it merged into the current page while it arrives
					const shown = base ? mergeStatements(base, text) : text;
					setLive({ source: shown, note: null });
				} else if (e.t === 'retry') {
					text = '';
					setLive((l) => ({
						source: base ?? l?.source ?? '',
						note: 'The first draft was refused by the checks; writing it again…',
					}));
				} else if (e.t === 'done') {
					setLive(null);
					onDone(e);
				} else if (e.t === 'error') {
					setLive(null);
					onError(e.message);
				}
			}).catch((err) => {
				setLive(null);
				onError(String(err));
			});
		},
		[],
	);
	return { live, run };
}

/** A saved OpenUI dashboard: live data for the host filters, change with AI (a change to what is already
    there waits for approval), recompose, version history, delete. */
export const CustomDashboard = ({
	dash,
	filters,
	onChange,
	onDelete,
}: {
	dash: CustomDash;
	filters: Filters;
	onChange: (d: CustomDash) => void;
	onDelete: () => void;
}) => {
	const router = useRouter();
	const tools = useEclTools();
	const { live, run } = useComposition();
	const [ask, setAsk] = useState('');
	const [error, setError] = useState<string | null>(null);
	const [confirm, setConfirm] = useState(false);
	const [pending, setPending] = useState<Version | null>(null);
	const [preview, setPreview] = useState<{
		id: number;
		no: number;
		source: string;
		proposal: boolean;
	} | null>(null);
	const [historyOpen, setHistoryOpen] = useState(false);
	const [refresh, setRefresh] = useState(0);
	const busy = live != null;
	const state = useMemo(() => stateOf(filters), [filters]);

	// a proposal waiting from before (another visit, another tab) is shown again
	useEffect(() => {
		let alive = true;
		versionsApi
			.list(dash.id)
			.then((r) => alive && setPending(r.pending))
			.catch(() => undefined);
		return () => {
			alive = false;
		};
	}, [dash.id]);

	const done = (e: Extract<StreamEvent, { t: 'done' }>) => {
		setRefresh((n) => n + 1);
		if (e.pending) {
			const p = e.pending as Version;
			setPending(p);
			setPreview(p.source ? { id: p.id, no: p.no, source: p.source, proposal: true } : null);
			return;
		}
		if (e.record) onChange(e.record as CustomDash);
	};
	const decided = (record: CustomDash | null) => {
		setPending(null);
		setPreview(null);
		setRefresh((n) => n + 1);
		if (record) onChange(record);
	};
	const edit = () => {
		if (!ask.trim() || busy) return;
		setError(null);
		void run(
			{ kind: 'edit', request: ask.trim(), dashboard_id: dash.id },
			dash.source,
			(e) => {
				done(e);
				setAsk('');
			},
			setError,
		);
	};
	const recompose = () => {
		setError(null);
		void run(
			{ kind: 'dashboard', request: dash.prompt, dashboard_id: dash.id },
			null,
			done,
			setError,
		);
	};
	// Dashboards from before live queries (no Query in their program) are upgraded on first open.
	const upgraded = useRef(false);
	useEffect(() => {
		if (upgraded.current || dash.source.includes('Query(')) return;
		upgraded.current = true;
		void run(
			{ kind: 'dashboard', request: dash.prompt, dashboard_id: dash.id },
			null,
			done,
			setError,
		);
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [dash.id]);
	const legacy = !dash.source.includes('Query(');

	const remove = async () => {
		try {
			await send(`/api/ecl-dashboard/custom/${dash.id}`, 'DELETE');
			onDelete();
		} catch (e) {
			setError(plainError(e));
		}
	};

	return (
		<div className={styles.customWrap}>
			<div className={styles.customBar}>
				<form
					className={styles.editForm}
					onSubmit={(e) => {
						e.preventDefault();
						edit();
					}}
				>
					<span className={styles.editMark} aria-hidden>
						✦
					</span>
					<input
						id={`edit-dashboard-${dash.id}`}
						className={styles.editInput}
						placeholder="Change this dashboard with AI, e.g. “add the ECL trend and put the table in a tab”"
						value={ask}
						onChange={(e) => setAsk(e.target.value)}
						disabled={busy}
						aria-label="Change this dashboard with AI"
					/>
					<button type="submit" className={styles.editBtn} disabled={busy || !ask.trim()}>
						{busy ? 'Working…' : 'Apply'}
					</button>
				</form>
				<div className={styles.customActions}>
					<button
						type="button"
						className={historyOpen ? styles.pillOn : styles.pill}
						aria-pressed={historyOpen}
						onClick={() => setHistoryOpen(!historyOpen)}
					>
						Version history
					</button>
					<button
						type="button"
						className={styles.pill}
						onClick={recompose}
						disabled={busy}
						title={`Asked for: ${dash.prompt}`}
					>
						↻ Recompose
					</button>
					{confirm ? (
						<>
							<button type="button" className={styles.dangerPill} onClick={remove}>
								Delete dashboard
							</button>
							<button
								type="button"
								className={styles.pill}
								onClick={() => setConfirm(false)}
							>
								Keep
							</button>
						</>
					) : (
						<button
							type="button"
							className={styles.pill}
							onClick={() => setConfirm(true)}
							disabled={busy}
						>
							Delete
						</button>
					)}
				</div>
			</div>
			{error && <p className={styles.error}>{error}</p>}
			{live?.note && <p className={styles.liveNote}>{live.note}</p>}
			{legacy && busy && (
				<p className={styles.liveNote}>Upgrading this dashboard to live queries…</p>
			)}
			{pending && !busy && (
				<Proposal
					dashId={dash.id}
					pending={pending}
					previewing={preview?.id === pending.id}
					onPreview={(on) =>
						on
							? versionsApi
									.get(dash.id, pending.id)
									.then((v) =>
										setPreview({
											id: v.id,
											no: v.no,
											source: v.source ?? '',
											proposal: true,
										}),
									)
									.catch(() => undefined)
							: setPreview(null)
					}
					onDecided={decided}
				/>
			)}
			{preview && !busy && (
				<p className={styles.previewNote} role="status">
					{preview.proposal
						? 'Previewing the proposed change: not applied yet.'
						: `Previewing version ${preview.no}: not the current dashboard.`}
					<button
						type="button"
						className={styles.linkBtn}
						onClick={() => setPreview(null)}
					>
						Show the current dashboard
					</button>
				</p>
			)}
			<div className={styles.customRow}>
				<div
					className={`${styles.customBody} ${preview && !busy ? styles.customPreview : ''}`}
				>
					<OpenUIPage
						key={`${dash.id}-${filters.region}-${filters.product}-${filters.period}${busy ? '-live' : ''}${preview ? `-v${preview.id}` : ''}`}
						source={
							live
								? live.source
								: preview
									? preview.source
									: legacy
										? ''
										: dash.source
						}
						tools={tools}
						state={state}
						streaming={busy}
						variant="dashboard"
						onAsk={(q) => router.push(`/chat?ask=${encodeURIComponent(q)}`)}
					/>
				</div>
				{historyOpen && (
					<History
						dashId={dash.id}
						refresh={refresh}
						previewId={preview && !preview.proposal ? preview.id : null}
						onPreview={(v) =>
							setPreview(
								v
									? {
											id: v.id,
											no: v.no,
											source: v.source ?? '',
											proposal: v.status === 'pending',
										}
									: null,
							)
						}
						onRestored={(record) => {
							setPreview(null);
							onChange(record);
						}}
						onClose={() => setHistoryOpen(false)}
					/>
				)}
			</div>
		</div>
	);
};

/** A dashboard being composed right now, drawn live while the agent writes it. */
export const DraftDashboard = ({
	prompt,
	filters,
	onCreated,
	onFailed,
}: {
	prompt: string;
	filters: Filters;
	onCreated: (d: CustomDash) => void;
	onFailed: (message: string) => void;
}) => {
	const tools = useEclTools();
	const { live, run } = useComposition();
	const started = useRef(false);
	const state = useMemo(() => stateOf(filters), [filters]);
	useEffect(() => {
		if (started.current) return;
		started.current = true;
		void run(
			{ kind: 'dashboard', request: prompt },
			null,
			(e) => onCreated(e.record as CustomDash),
			onFailed,
		);
	}, [prompt, run, onCreated, onFailed]);
	const src = live?.source ?? '';
	return (
		<div className={styles.customWrap}>
			<div className={styles.customBar}>
				<p className={styles.customPrompt}>
					<span>Composing</span> {prompt}
				</p>
			</div>
			{live?.note && <p className={styles.liveNote}>{live.note}</p>}
			<div className={styles.customBody}>
				{src.includes('Page(') ? (
					<OpenUIPage
						source={src}
						tools={tools}
						state={state}
						streaming
						variant="dashboard"
					/>
				) : (
					<div className={styles.composingIntro}>
						<span className={styles.spinViolet} /> The agent is designing your
						dashboard…
					</div>
				)}
			</div>
		</div>
	);
};

/** "+": describe a dashboard; it is then composed live in its own tab. */
export const ComposeDialog = ({
	onClose,
	onSubmit,
}: {
	onClose: () => void;
	onSubmit: (prompt: string) => void;
}) => {
	const [prompt, setPrompt] = useState('');
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [onClose]);
	const submit = () => prompt.trim() && onSubmit(prompt.trim());

	return createPortal(
		<div className={styles.portalRoot}>
			<div
				className={styles.overlay}
				role="dialog"
				aria-modal="true"
				aria-label="New custom dashboard"
				onClick={onClose}
			>
				<div className={styles.composer} onClick={(e) => e.stopPropagation()}>
					<p className={styles.modalEyebrow}>New custom dashboard · composed live</p>
					<h2 className={styles.composerTitle}>What should it show?</h2>
					<textarea
						id="custom-dashboard-prompt"
						className={styles.composerInput}
						rows={3}
						placeholder="e.g. ECL by country and sector with the largest stage 3 exposures"
						value={prompt}
						onChange={(e) => setPrompt(e.target.value)}
						onKeyDown={(e) => {
							if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) submit();
						}}
						autoFocus
					/>
					<div className={styles.composerExamples}>
						{EXAMPLES.map((ex) => (
							<button
								key={ex}
								type="button"
								className={styles.exampleChip}
								onClick={() => setPrompt(ex)}
							>
								{ex}
							</button>
						))}
					</div>
					<div className={styles.composerActions}>
						<button
							type="button"
							className={styles.limeBtn}
							onClick={submit}
							disabled={!prompt.trim()}
						>
							✦ Compose live
						</button>
						<button type="button" className={styles.ghostBtn} onClick={onClose}>
							Cancel
						</button>
					</div>
					<p className={styles.genMeta}>
						The agent writes the page and you watch it build. It types no figures: every
						chart reads the live data through a query, follows your filters and period,
						and lets you click through to the chat.
					</p>
				</div>
			</div>
		</div>,
		document.body,
	);
};
