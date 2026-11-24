// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* The cockpit's widget pop-up (photos 02, 04, 06, 08, 09, 11, 13, 14, 15, 17): breadcrumb, tabs "✦ AI Insights" and
   "Structure", the widget enlarged on the left, the stored AI analysis and its recommended actions on the right, and
   the footer. The analysis is the one the AI refresh stored for the card's tile; opening the pop-up never writes one.
   Footer: Ask in chat (the chat with the question filled in), Open in workflow (a Work item for this widget, created
   by the person who clicks), Dismiss. "Notify owner" is left out: no endpoint notifies a widget's owner yet. */

import { PopupContext } from '@/components/packs/charts';
import { useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useModulePortal } from '@/core/theme/ModuleTheme';
import { useRouter } from 'next/navigation';
import { useQuery, type QueryClient } from '@tanstack/react-query';
import { getJson, sendJson, type Tile } from '@/components/packs/tiles';
import { useEscape } from './kit';
import c from '@/components/fpaCockpit/cockpit.module.css';
import { plainError } from '@/lib/failText';

type Graded = { text: string; grounded?: boolean; ungrounded_numbers?: string[] };
type Insight = {
	none?: boolean;
	stored?: boolean;
	headline?: Graded;
	findings?: (Graded & { title?: string; severity?: string })[];
	actions?: (Graded & { owner?: string })[];
	generated_at?: string;
	data_changed?: boolean;
};

const storedInsightQuery = (dashId: string, tileId: string, query: string) => ({
	queryKey: ['packs', 'insight', 'stored', dashId, tileId, query],
	queryFn: () =>
		getJson<Insight>(
			`/api/packs/dashboards/${encodeURIComponent(dashId)}/tiles/${encodeURIComponent(tileId)}/insight?${query}&stored_only=true`,
		).catch((): Insight => ({ none: true })),
	staleTime: 5 * 60_000,
});

/** Reads the stored analyses of a dashboard's cards ahead of a click (stored only: no model runs), so a pop-up opens
 *  with its analysis already there. */
export function prefetchStoredInsights(
	qc: QueryClient,
	dashId: string,
	tileIds: string[],
	query: string,
) {
	for (const id of tileIds) void qc.prefetchQuery(storedInsightQuery(dashId, id, query));
}

export type PopupSpec = {
	/** the card's tile: its stored analysis is shown */
	tileId: string;
	title: string;
	subtitle?: string | null;
	body: ReactNode;
	/** the tiles the widget reads (Structure tab) */
	tiles: Tile[];
	how?: string;
	/** a wide widget: the AI Insights go under it (photos 08, 11, 13, 17) */
	wide?: boolean;
};

export function Popup({
	spec,
	dashId,
	dashTitle,
	query,
	onClose,
}: {
	spec: PopupSpec;
	dashId: string;
	dashTitle: string;
	/** period and filters, as a query string */
	query: string;
	onClose: () => void;
}) {
	const router = useRouter();
	const container = useModulePortal();
	const [tab, setTab] = useState<'ai' | 'structure'>('ai');
	const [busy, setBusy] = useState(false);
	const [msg, setMsg] = useState<string | null>(null);
	useEscape(onClose);

	// the stored analysis, kept per tile, period and filters: opening the same card again is instant
	const insightQuery = useQuery(storedInsightQuery(dashId, spec.tileId, query));
	const insight = insightQuery.data ?? null;
	const loading = insightQuery.isPending;

	const ask = `${dashTitle} · ${spec.title}: what changed in this period, why, and what should we do?`;
	const openInWorkflow = async () => {
		setBusy(true);
		setMsg(null);
		try {
			const it = await sendJson<{ id?: string; item?: { id?: string } }>(
				'/api/work/items',
				'POST',
				{
					title: `${dashTitle} · ${spec.title}`.slice(0, 200),
					description: `Follow-up on the widget "${spec.title}" of the dashboard ${dashTitle} (${window.location.pathname}${window.location.search}).`,
					type: 'investigation',
					module_id: 'budgeting_fpa',
				},
			);
			const id = it.id ?? it.item?.id;
			if (id) router.push(`/work/items/${encodeURIComponent(id)}`);
			else setMsg('The work item was created; find it under Work.');
		} catch (e) {
			setMsg(plainError(e));
		} finally {
			setBusy(false);
		}
	};

	const has = insight && !insight.none && insight.headline;
	return createPortal(
		<PopupContext.Provider value>
			<div className={c.root} style={{ minHeight: 0, background: 'none' }}>
				<div className={c.overlay} onClick={onClose}>
					<div
						className={c.modal}
						role="dialog"
						aria-modal="true"
						aria-label={spec.title}
						onClick={(e) => e.stopPropagation()}
					>
						<button
							type="button"
							className={c.close}
							onClick={onClose}
							aria-label="Close"
						>
							×
						</button>
						<h2 className={c.modalTitle}>{spec.title}</h2>
						{spec.subtitle ? <p className={c.modalSub}>{spec.subtitle}</p> : null}
						<p className={c.crumb}>{dashTitle}</p>
						<div className={c.tabs} role="tablist">
							<button
								type="button"
								role="tab"
								aria-selected={tab === 'ai'}
								className={`${c.tab} ${tab === 'ai' ? c.tabOn : ''}`}
								onClick={() => setTab('ai')}
							>
								✦ AI Insights
							</button>
							<button
								type="button"
								role="tab"
								aria-selected={tab === 'structure'}
								className={`${c.tab} ${tab === 'structure' ? c.tabOn : ''}`}
								onClick={() => setTab('structure')}
							>
								Structure
							</button>
						</div>
						{tab === 'ai' ? (
							<div className={spec.wide ? c.modalStack : c.modalGrid}>
								<div style={{ minWidth: 0 }}>{spec.body}</div>
								<aside className={c.ai} aria-live="polite">
									<h3>AI Insights</h3>
									{loading ? (
										<p>Reading the stored analysis…</p>
									) : has ? (
										<>
											<p>{insight.headline?.text}</p>
											<ul>
												{(insight.findings ?? []).map((x, i) => (
													<li key={i}>
														{x.title ? <b>{x.title}. </b> : null}
														{x.text}
													</li>
												))}
											</ul>
											{insight.generated_at ? (
												<p className={c.aiFine}>
													Stored{' '}
													{insight.generated_at
														.slice(0, 16)
														.replace('T', ' ')}
													{insight.data_changed
														? ' · the data changed since'
														: ''}
												</p>
											) : null}
										</>
									) : (
										<p>No stored analysis for this widget yet.</p>
									)}
									<h3 style={{ marginTop: 18 }}>Recommended actions</h3>
									{has && insight.actions?.length ? (
										<ul>
											{insight.actions.map((a, i) => (
												<li key={i}>
													{a.text}
													{a.owner ? (
														<span className={c.small}>
															{' '}
															· {a.owner}
														</span>
													) : null}
												</li>
											))}
										</ul>
									) : (
										<p>{loading ? '…' : 'No recommendation yet.'}</p>
									)}
									<p className={c.aiFine}>
										AI proposes, a person decides. Nothing changes until then.
									</p>
								</aside>
							</div>
						) : (
							<div className={c.ai}>
								<p>{spec.how ?? spec.subtitle}</p>
								{spec.tiles.map((t) => (
									<div key={t.id} style={{ marginBottom: 12 }}>
										<p style={{ margin: 0 }}>
											<b>{t.title ?? t.id}</b> · {t.rows.length} rows
											{t.subtitle ? ` · ${t.subtitle}` : ''}
										</p>
										<p className={c.small} style={{ margin: '2px 0 0' }}>
											Read from:{' '}
											{(t.source_labels?.length
												? t.source_labels.map((x) => x.label)
												: t.sources
											).join(', ') || '—'}
										</p>
									</div>
								))}
							</div>
						)}
						<div className={c.footer}>
							<a
								className={`${c.btn} ${c.btnPrimary}`}
								href={`/chat?ask=${encodeURIComponent(ask)}`}
							>
								Ask in chat
							</a>
							<button
								type="button"
								className={c.btn}
								onClick={openInWorkflow}
								disabled={busy}
							>
								{busy ? 'Opening…' : 'Open in workflow'}
							</button>
							<button type="button" className={c.btn} onClick={onClose}>
								Dismiss
							</button>
							{msg ? <span className={c.small}>{msg}</span> : null}
						</div>
					</div>
				</div>
			</div>
		</PopupContext.Provider>,
		container ?? document.body,
	);
}
