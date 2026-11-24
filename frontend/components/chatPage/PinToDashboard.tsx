'use client';

/* "Pin to dashboard" under a data answer: the answer's visual becomes a tile on one of the person's own dashboards
   (or a new one). The browser sends only which conversation and which query; the API checks that the chat ran that
   query for this person, re-runs it read-only and keeps it, so the tile stays live. No model is asked anything. */

import { useEffect, useMemo, useState, type FormEvent } from 'react';
import Link from 'next/link';
import type { ChatMessage } from '@/types/chat';
import { turnOf, useCanvas } from '@/components/canvas/CanvasContext';
import styles from './PinToDashboard.module.css';
import { failText, plainError } from '@/lib/failText';

type Mine = { id: number; title: string; mine: boolean; tiles: unknown[] };
export type ChatVisual = {
	type: 'line' | 'area' | 'bar' | 'hbar' | 'grouped-bar' | 'delta' | 'kpis' | 'table';
	x?: string;
	values: string[];
	labels: Record<string, string>;
	format?: 'number' | 'compact' | 'percent' | 'currency';
};
type ChartFence = {
	type?: string;
	title?: string;
	x?: { key?: string; label?: string };
	y?: { format?: string; label?: string };
	series?: { key?: string; label?: string }[];
};

const CHART_TYPES = ['line', 'area', 'bar', 'hbar', 'grouped-bar', 'delta'];
const FORMATS = ['number', 'compact', 'percent', 'currency'];

/** The first chart of an answer, as the chat drew it (without its rows: the API reads those itself). */
export function chartFence(content: string): ChartFence | null {
	const m = /```(chart|chart-carousel)\s*\n([\s\S]*?)```/.exec(content);
	if (!m) return null;
	try {
		const spec = JSON.parse(m[2]);
		return (m[1] === 'chart' ? spec : spec.charts?.[0]) ?? null;
	} catch {
		return null;
	}
}

/** How the chat showed the answer: its chart, or key figures for one row, or a table. */
export function visualOf(chart: ChartFence | null, rows: Record<string, unknown>[]): ChatVisual {
	const columns = rows[0] ? Object.keys(rows[0]) : [];
	const numeric = columns.filter((c) => rows.some((r) => typeof r[c] === 'number'));
	if (chart && CHART_TYPES.includes(String(chart.type)) && chart.x?.key) {
		const values = (chart.series ?? []).map((s) => s.key).filter((k): k is string => !!k);
		const labels: Record<string, string> = {};
		for (const s of chart.series ?? []) if (s.key && s.label) labels[s.key] = s.label;
		if (chart.x.label) labels[chart.x.key] = chart.x.label;
		return {
			type: chart.type as ChatVisual['type'],
			x: chart.x.key,
			values: values.length ? values : numeric.filter((c) => c !== chart.x?.key),
			labels,
			format: FORMATS.includes(String(chart.y?.format))
				? (chart.y?.format as ChatVisual['format'])
				: undefined,
		};
	}
	if (rows.length === 1 && numeric.length)
		return { type: 'kpis', values: numeric.slice(0, 6), labels: {} };
	return { type: 'table', values: [], labels: {} };
}

const PIN = 'M9 4h6l-1 6 3 3v2H7v-2l3-3-1-6zM12 15v6';

export function PinToDashboard({ message }: { message: ChatMessage }) {
	const ctx = useCanvas();
	const turn = useMemo(() => (ctx ? turnOf(ctx.messages, message.id) : null), [ctx, message.id]);
	const [open, setOpen] = useState(false);
	if (!ctx || !turn?.last || !ctx.conversationId) return null;
	const { sql, rows, message_id, question } = turn.answer;
	if (!sql || !rows.length || /^\s*PREDICT/i.test(sql)) return null;
	const isLatest = ctx.messages[ctx.messages.length - 1]?.id === message.id;
	if (ctx.isLoading && isLatest) return null;
	const chartMsg = ctx.messages.find((m) => m.id === message_id);
	const chart = chartMsg ? chartFence(chartMsg.content) : null;
	return (
		<>
			<button
				type="button"
				className={styles.pinBtn}
				onClick={() => setOpen(true)}
				title="Pin this visual to one of your dashboards"
				aria-haspopup="dialog"
			>
				<svg
					viewBox="0 0 24 24"
					width="13"
					height="13"
					fill="none"
					stroke="currentColor"
					strokeWidth="1.9"
					strokeLinecap="round"
					strokeLinejoin="round"
					aria-hidden
				>
					<path d={PIN} />
				</svg>
				Pin to dashboard
			</button>
			{open && (
				<PinDialog
					conversationId={ctx.conversationId}
					sql={sql}
					visual={visualOf(chart, rows)}
					title={(chart?.title || question || 'Pinned from chat').slice(0, 80)}
					onClose={() => setOpen(false)}
				/>
			)}
		</>
	);
}

async function call<T>(url: string, init?: RequestInit): Promise<T> {
	const res = await fetch(url, {
		cache: 'no-store',
		...init,
		headers: init?.body ? { 'Content-Type': 'application/json' } : undefined,
	});
	if (!res.ok) {
		let msg = failText(res.status);
		try {
			const b = await res.json();
			msg = typeof b.detail === 'string' ? b.detail : (b.error ?? msg);
		} catch {
			/* keep */
		}
		throw new Error(msg);
	}
	return res.json() as Promise<T>;
}

const NEW = 'new';

function PinDialog({
	conversationId,
	sql,
	visual,
	title,
	onClose,
}: {
	conversationId: string;
	sql: string;
	visual: ChatVisual;
	title: string;
	onClose: () => void;
}) {
	const [list, setList] = useState<Mine[] | null>(null);
	const [pick, setPick] = useState<string>('');
	const [name, setName] = useState('');
	const [tileTitle, setTileTitle] = useState(title);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [done, setDone] = useState<{ id: number; title: string } | null>(null);

	useEffect(() => {
		call<{ dashboards: Mine[] }>('/api/packs/custom-dashboards')
			.then((d) => {
				const mine = d.dashboards.filter((x) => x.mine);
				setList(mine);
				setPick(mine[0] ? String(mine[0].id) : NEW);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [onClose]);

	const submit = async (e: FormEvent) => {
		e.preventDefault();
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			let id = Number(pick);
			let dashTitle = list?.find((d) => d.id === id)?.title ?? '';
			if (pick === NEW) {
				const made = await call<Mine>('/api/packs/custom-dashboards', {
					method: 'POST',
					body: JSON.stringify({ title: name.trim() }),
				});
				id = made.id;
				dashTitle = made.title;
			}
			await call(`/api/packs/custom-dashboards/${id}/pins`, {
				method: 'POST',
				body: JSON.stringify({
					conversation_id: conversationId,
					sql,
					visual,
					title: tileTitle.trim(),
				}),
			});
			setDone({ id, title: dashTitle });
		} catch (err) {
			setError((err as Error).message);
		}
		setBusy(false);
	};

	return (
		<div className={styles.overlay} onClick={onClose}>
			<div
				role="dialog"
				aria-modal="true"
				aria-label="Pin to a dashboard"
				className={styles.dialog}
				onClick={(e) => e.stopPropagation()}
			>
				{done ? (
					<div className={styles.form}>
						<p className={styles.eyebrow}>Pinned</p>
						<h2 className={styles.title}>On “{done.title}”</h2>
						<p className={styles.text}>
							The tile re-reads the same query each time the dashboard opens, so its
							figures stay current.
						</p>
						<div className={styles.actions}>
							<button type="button" className={styles.btn} onClick={onClose}>
								Close
							</button>
							<Link className={styles.btnDark} href={`/dashboards/mine/${done.id}`}>
								Open dashboard
							</Link>
						</div>
					</div>
				) : (
					<form className={styles.form} onSubmit={submit}>
						<p className={styles.eyebrow}>
							Pin to dashboard · keeps this answer’s query
						</p>
						<h2 className={styles.title}>Pin this visual</h2>
						<label className={styles.label} htmlFor="pin-title">
							Tile title
						</label>
						<input
							id="pin-title"
							className={styles.input}
							value={tileTitle}
							maxLength={80}
							onChange={(e) => setTileTitle(e.target.value)}
						/>
						<fieldset className={styles.choices}>
							<legend className={styles.label}>Dashboard</legend>
							{!list && !error && <div className={styles.skeleton} />}
							{list?.map((d) => (
								<label
									key={d.id}
									className={
										pick === String(d.id)
											? `${styles.choice} ${styles.choiceOn}`
											: styles.choice
									}
								>
									<input
										type="radio"
										name="pin-dash"
										value={d.id}
										checked={pick === String(d.id)}
										onChange={() => setPick(String(d.id))}
									/>
									<span>{d.title}</span>
									<small>{d.tiles.length} tiles</small>
								</label>
							))}
							{list && (
								<label
									className={
										pick === NEW
											? `${styles.choice} ${styles.choiceOn}`
											: styles.choice
									}
								>
									<input
										type="radio"
										name="pin-dash"
										value={NEW}
										checked={pick === NEW}
										onChange={() => setPick(NEW)}
									/>
									<span>New dashboard</span>
								</label>
							)}
							{pick === NEW && (
								<input
									className={styles.input}
									aria-label="New dashboard name"
									placeholder="e.g. My weekly review"
									value={name}
									maxLength={80}
									onChange={(e) => setName(e.target.value)}
									autoFocus
								/>
							)}
						</fieldset>
						{error && <p className={styles.error}>{error}</p>}
						<div className={styles.actions}>
							<button type="button" className={styles.btn} onClick={onClose}>
								Cancel
							</button>
							<button
								type="submit"
								className={styles.btnDark}
								disabled={
									busy ||
									!list ||
									!tileTitle.trim() ||
									(pick === NEW && !name.trim())
								}
							>
								{busy ? 'Pinning…' : 'Pin'}
							</button>
						</div>
					</form>
				)}
			</div>
		</div>
	);
}
