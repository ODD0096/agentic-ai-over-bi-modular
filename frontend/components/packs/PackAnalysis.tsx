'use client';

/* The two purple pop-ups of a pack dashboard, in the same look as the bank's dashboard:
   - Analyse: a tile opened large, with what stands out, why it is flagged, what to do and the evidence behind it.
     The analysis is saved; Refresh writes it again only when the tile's rows have changed. Every figure in it is
     checked against the rows, and a figure that is not in them is shown as such.
   - Compose: describe a dashboard; it is made from the organisation's tiles that fit, plus checked AI tiles. */

import { useCallback, useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { createPortal } from 'react-dom';
import E from '@components/eclRiskPage/eclRisk.module.css';
import P from './packs.module.css';
import { Change, FitContext, PopupContext, fmt, fmtDate, type Fmt } from './charts';
import { uiLang } from '@lib/i18n/lang';
import { TileBody, fq, getJson, sendJson, type Glossary, type Target, type Tile } from './tiles';
import { plainError } from '@lib/failText';
import { dashboardsBrowserService } from '@core/services/browser/dashboards';

type Graded = { text: string; grounded: boolean; ungrounded_numbers: string[] };
type Insight = {
	headline: Graded;
	headline_grounded?: boolean;
	findings: (Graded & { title: string; severity: 'high' | 'medium' | 'low' })[];
	actions: (Graded & { owner: string })[];
	evidence: { title: string; text: string; source: string; calc: string }[];
	generated_at: string;
	stored: boolean;
	data_changed: boolean;
	/** the figures changed since this analysis was written (VE-P1-06): shown as out of date, never signed off */
	stale?: boolean;
	for_signoff?: boolean;
	refresh_result: 'unchanged' | 'regenerated' | 'new' | null;
	model: string;
};

const SEV: Record<string, string> = { high: 'High', medium: 'Medium', low: 'Low' };

function useEscape(onClose: () => void) {
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [onClose]);
}

const Skeleton = ({ lines = 5 }: { lines?: number }) => (
	<div className={E.skelList}>
		<p className={E.genMeta}>Claude is reading the data…</p>
		{Array.from({ length: lines }, (_, i) => (
			<span key={i} className={E.skelLine} style={{ width: `${92 - (i % 3) * 14}%` }} />
		))}
	</div>
);

export function AnalyseModal({
	dashId,
	tile,
	kpis,
	targets,
	glossary,
	period,
	filters,
	scope,
	onClose,
	look = 'glass',
	visual,
	wide = false,
	selfContained = false,
}: {
	/** a view of its own instead of the tile's chart (e.g. the three statements' monthly breakdown) */
	visual?: ReactNode;
	/** the visual on top across the full width, AI Insights and the recommendations side by side below it */
	wide?: boolean;
	/** the visual carries its own AI Insights and recommendations (the forecast detail): none is written here */
	selfContained?: boolean;
	dashId: string;
	tile: Tile;
	kpis?: Tile;
	targets: Target[];
	glossary: Glossary[];
	period: string;
	filters: string;
	/** e.g. "Azirra Basin Energy · All divisions · 1 Jul – 30 Sep 2026 vs 1 Apr – 30 Jun 2026" */
	scope: string;
	onClose: () => void;
	/** "glass" (default): the frosted look of Home and the dashboards (CLAUDE.md hard rule); "classic": the old
	    accent-gradient panel */
	look?: 'glass' | 'classic';
}) {
	const tileId = tile.key ?? tile.id;
	// an analysis already read in this tab (same tile, period, filters, language) opens at once
	const qc = useQueryClient();
	const cacheKey = ['packs', 'insight', dashId, tileId, period, filters, uiLang()];
	const cached = qc.getQueryData<Insight>(cacheKey) ?? null;
	const [insight, setInsight] = useState<Insight | null>(cached);
	const [loading, setLoading] = useState(!cached);
	const [error, setError] = useState<string | null>(null);
	const [showEvidence, setShowEvidence] = useState(false);

	const load = useCallback(
		async (refresh: boolean) => {
			setLoading(true);
			setError(null);
			try {
				const q = new URLSearchParams({
					period,
					...fq(filters),
					lang: uiLang(),
					...(refresh ? { refresh: 'true' } : {}),
				});
				const read = () =>
					getJson<Insight>(
						`/api/packs/dashboards/${encodeURIComponent(dashId)}/tiles/${encodeURIComponent(tileId)}/insight?${q}`,
					);
				const key = ['packs', 'insight', dashId, tileId, period, filters, uiLang()];
				if (refresh) {
					const fresh = await read();
					qc.setQueryData(key, fresh);
					setInsight(fresh);
				} else {
					setInsight(
						await qc.fetchQuery({
							queryKey: key,
							queryFn: read,
							staleTime: 5 * 60_000,
						}),
					);
				}
			} catch (e) {
				setError(plainError(e));
			} finally {
				setLoading(false);
			}
		},
		[dashId, tileId, period, filters, qc],
	);
	useEffect(() => {
		if (!selfContained) void load(false);
	}, [load, selfContained]);
	useEscape(onClose);

	const heads = selfContained ? [] : (kpis?.rows ?? []).slice(0, 4);

	return createPortal(
		<div className={look === 'glass' ? `${E.portalRoot} ${E.glassLook}` : E.portalRoot}>
			<div className={E.overlay} onClick={onClose}>
				{/* the dialog is the panel itself (at most the viewport minus 40px, scrolling inside), not the overlay */}
				<div
					className={E.modal}
					role="dialog"
					aria-modal="true"
					aria-label={`${tile.title} · ${scope}`}
					onClick={(e) => e.stopPropagation()}
				>
					<button type="button" className={E.close} onClick={onClose} aria-label="Close">
						×
					</button>
					<h2 className={E.modalTitle}>{tile.title}</h2>

					<div className={E.headline} data-no-translate>
						{insight ? (
							<>
								<p
									className={
										loading || (insight.stale ?? insight.data_changed)
											? E.dim
											: ''
									}
								>
									{insight.headline.text}
								</p>
								{(insight.headline_grounded ?? insight.headline.grounded) ===
									false && (
									<small className={E.ungrounded}>
										Not in the data:{' '}
										{insight.headline.ungrounded_numbers.join(', ')}
									</small>
								)}
								{(insight.stale ?? insight.data_changed) && !loading && (
									<small className={E.ungrounded} role="status">
										Out of date: the figures changed since this analysis was
										written. Not for sign-off — refresh to write it again.
									</small>
								)}
							</>
						) : selfContained ? (
							// the visual reads its own analysis: the tile says what it shows instead
							<p>{tile.subtitle}</p>
						) : error ? null : (
							<span className={E.skelLine} style={{ width: '70%', height: 22 }} />
						)}
					</div>

					<div
						className={
							tile.type === 'table' || tile.type === 'exceptions' || wide
								? `${E.modalGrid} ${E.modalTable}`
								: E.modalGrid
						}
					>
						<div className={E.modalLeft}>
							<div className={E.modalChart} data-no-translate>
								{visual ?? (
									// a chart fills the pop-up's chart card (the references: large, airy plots)
									<FitContext.Provider value>
										<PopupContext.Provider value>
											<div className={P.modalFill}>
												<TileBody
													tile={tile}
													targets={targets}
													glossary={glossary}
												/>
											</div>
										</PopupContext.Provider>
									</FitContext.Provider>
								)}
							</div>
							{heads.length > 0 && (
								<div className={E.modalKpis} data-no-translate>
									{heads.map((r) => {
										const f = (String(r.format ?? 'number') as Fmt) || 'number';
										// the chip keeps the KPI's unit and, where its source has no region, says so as
										// the KPI row does (business review FF-V-01)
										const unit =
											r.unit && f !== 'pct' ? ` ${String(r.unit)}` : '';
										const allRegions = String(r.sub ?? '').includes(
											'· all regions',
										);
										return (
											<div key={String(r.label)}>
												<span>
													{String(r.label)}
													{allRegions ? ' · all regions' : ''}
												</span>
												<b>
													{fmt(r.value, f)}
													{unit ? <small>{unit}</small> : null}
												</b>
												{'prev' in r && (
													<small>
														<Change
															value={r.value}
															prev={r.prev}
															f={f}
															better={String(r.better ?? 'up')}
															dark={look === 'classic'}
														/>
													</small>
												)}
											</div>
										);
									})}
								</div>
							)}
						</div>

						{selfContained ? null : (
							<>
								<div className={E.modalCol}>
									<h3 className={E.modalH}>AI Insights</h3>
									{error && <p className={E.modalError}>{error}</p>}
									{!insight && loading && <Skeleton lines={6} />}
									{insight && (
										<ol
											className={`${E.findings} ${loading ? E.dim : ''}`}
											data-no-translate
										>
											{insight.findings.map((f, i) => (
												<li key={i}>
													<span className={E.findNo}>
														{String(i + 1).padStart(2, '0')}
													</span>
													<div>
														<div className={E.findHead}>
															<b>{f.title}</b>
															<span
																className={E[`sev_${f.severity}`]}
															>
																{SEV[f.severity]}
															</span>
														</div>
														<p>{f.text}</p>
														{!f.grounded && (
															<small className={E.ungrounded}>
																Not in the data:{' '}
																{f.ungrounded_numbers.join(', ')}
															</small>
														)}
													</div>
												</li>
											))}
										</ol>
									)}
								</div>

								<div className={E.modalCol}>
									<h3 className={E.modalH}>Recommended actions</h3>
									{!insight && loading && <Skeleton lines={4} />}
									{insight && (
										<ul
											className={`${E.actions} ${loading ? E.dim : ''}`}
											data-no-translate
										>
											{insight.actions.map((a, i) => (
												<li key={i}>
													<span className={E.owner}>{a.owner}</span>
													<p>{a.text}</p>
													{!a.grounded && (
														<small className={E.ungrounded}>
															Not in the data:{' '}
															{a.ungrounded_numbers.join(', ')}
														</small>
													)}
												</li>
											))}
										</ul>
									)}
									<div className={E.modalActions}>
										<button
											type="button"
											className={E.limeBtn}
											onClick={() => load(true)}
											disabled={loading}
										>
											{loading ? (
												<span className={E.spin} />
											) : (
												<span aria-hidden>↻</span>
											)}
											{loading
												? 'Checking for new data…'
												: 'Refresh analysis'}
										</button>
										<button
											type="button"
											className={E.ghostBtn}
											onClick={() => setShowEvidence((v) => !v)}
											disabled={!insight}
										>
											{showEvidence ? 'Hide evidence' : 'View evidence'}
										</button>
										<a
											className={E.ghostBtn}
											href={`/chat?ask=${encodeURIComponent(tile.ask ?? `${tile.title}: what changed in this period and why?`)}`}
										>
											Ask in chat
										</a>
									</div>
									{insight?.refresh_result === 'unchanged' && !loading && (
										<p className={E.refreshNote}>
											No new data since this analysis was made, so it was
											kept.
										</p>
									)}
									{insight?.refresh_result === 'regenerated' && !loading && (
										<p className={E.refreshNote}>
											New data found. The analysis was written again and
											saved.
										</p>
									)}
									{insight?.data_changed && !loading && (
										<p className={E.refreshNote}>
											The data has changed since this analysis. Refresh to
											update it.
										</p>
									)}
								</div>
							</>
						)}
					</div>
					{showEvidence && insight && (
						<section className={E.evidence} aria-label="Evidence">
							<h3 className={E.modalH}>Evidence</h3>
							<div className={E.evGrid}>
								{insight.evidence.map((e) => (
									<article key={e.title} className={E.evItem}>
										<h4>{e.title}</h4>
										<p>{e.text}</p>
										{e.calc && (
											<p className={E.evCalc}>
												<span>How it is calculated</span>
												{e.calc}
											</p>
										)}
										<p className={E.evSource}>
											<span>Source</span>
											{e.source}
										</p>
									</article>
								))}
							</div>
						</section>
					)}
				</div>
			</div>
		</div>,
		document.body,
	);
}

/** The scope line of the pop-up: organisation, filter and the two periods compared. */
export function scopeLine(
	org: string | undefined,
	divisionLabel: string,
	w: Record<string, string> | undefined,
) {
	const parts = [org, divisionLabel].filter(Boolean) as string[];
	// a window compared with a budget of the same months has no previous window: only its own dates are named
	if (w?.cur_start)
		parts.push(
			w.prev_start
				? `${fmtDate(w.cur_start)} – ${fmtDate(w.cur_end)} vs ${fmtDate(w.prev_start)} – ${fmtDate(w.prev_end)}`
				: `${fmtDate(w.cur_start)} – ${fmtDate(w.cur_end)}`,
		);
	return parts.join(' · ');
}

export function ComposeDialog({
	examples,
	period,
	filters,
	onClose,
	onCreated,
	onEmpty,
}: {
	examples: string[];
	period: string;
	filters: string;
	onClose: () => void;
	onCreated: (id: number) => void;
	/** start an empty dashboard and add tiles by hand */
	onEmpty: () => void;
}) {
	const [prompt, setPrompt] = useState('');
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	useEscape(() => !busy && onClose());
	// three dashboards suggested for this person (their function, tasks, questions and the organisation's modules);
	// made in the background, refreshed on request
	const [sugg, setSugg] = useState<{
		items: { title: string; prompt: string; why: string }[];
		status: string;
	} | null>(null);
	const [tick, setTick] = useState(0);
	useEffect(() => {
		let live = true;
		let timer: ReturnType<typeof setTimeout> | undefined;
		const read = () =>
			dashboardsBrowserService
				.listSuggestions()
				.then((r) => (r.ok ? r.json() : null))
				.then((d) => {
					if (!live || !d) return;
					setSugg(d);
					if (d.status === 'running') timer = setTimeout(read, 3000);
				})
				.catch(() => undefined);
		void read();
		return () => {
			live = false;
			if (timer) clearTimeout(timer);
		};
	}, [tick]);
	const refresh = async () => {
		setSugg((x) => (x ? { ...x, status: 'running' } : { items: [], status: 'running' }));
		await dashboardsBrowserService.refreshSuggestions().catch(() => undefined);
		setTick((n) => n + 1);
	};

	// the interview: a few questions that sharpen the request before the dashboard is composed (answer or skip)
	type Q = { question: string; options: string[]; multiple: boolean };
	const [questions, setQuestions] = useState<Q[] | null>(null);
	const [picks, setPicks] = useState<Record<number, string[]>>({});
	const [other, setOther] = useState<Record<number, string>>({});
	const [asking, setAsking] = useState(false);
	type Composed = { id: number; added: number; skipped?: { question: string; reason: string }[] };
	const [outcome, setOutcome] = useState<Composed | null>(null);
	const answersFor = (qs: Q[]) =>
		qs
			.map((q, i) => ({
				question: q.question,
				answer: [...(picks[i] ?? []), ...(other[i]?.trim() ? [other[i].trim()] : [])].join(
					'; ',
				),
			}))
			.filter((a) => a.answer);
	const compose = async (answers: { question: string; answer: string }[]) => {
		setBusy(true);
		setError(null);
		try {
			const d = await sendJson<Composed>('/api/packs/custom-dashboards/compose', 'POST', {
				prompt: prompt.trim(),
				period,
				filters: fq(filters),
				answers,
			});
			// parts that would need a new query are not written here (ADR-14): say so before opening the dashboard
			if (d.skipped?.length) {
				setOutcome(d);
				setBusy(false);
			} else onCreated(d.id);
		} catch (e) {
			setError(plainError(e));
			setBusy(false);
		}
	};
	const submit = async () => {
		if (!prompt.trim() || busy || asking) return;
		if (questions) return compose(answersFor(questions));
		setAsking(true);
		setError(null);
		try {
			const r = await sendJson<{ questions: Q[] }>(
				'/api/packs/custom-dashboards/interview',
				'POST',
				{ prompt: prompt.trim() },
			);
			setAsking(false);
			if (r.questions.length) {
				setQuestions(r.questions);
				setPicks({});
				setOther({});
			} else void compose([]);
		} catch {
			// no interview (the model is busy or the composer asks nothing): compose from the request as written
			setAsking(false);
			void compose([]);
		}
	};
	const pick = (i: number, q: Q, o: string) =>
		setPicks((x) => {
			const cur = x[i] ?? [];
			const next = cur.includes(o)
				? cur.filter((v) => v !== o)
				: q.multiple
					? [...cur, o]
					: [o];
			return { ...x, [i]: next };
		});

	return createPortal(
		<div className={E.portalRoot}>
			<div
				className={E.overlay}
				role="dialog"
				aria-modal="true"
				aria-label="New dashboard"
				onClick={() => !busy && (outcome ? onCreated(outcome.id) : onClose())}
			>
				<div className={E.composer} onClick={(e) => e.stopPropagation()}>
					<p className={E.modalEyebrow}>New dashboard · composed by the agent</p>
					{outcome ? (
						<div role="status">
							<h2 className={E.composerTitle}>
								{outcome.added
									? `Made with ${outcome.added} tile${outcome.added === 1 ? '' : 's'} from your library`
									: 'No library tile fits yet'}
							</h2>
							<p className={E.genMeta}>
								{outcome.skipped!.length === 1
									? 'This part needs'
									: 'These parts need'}{' '}
								a new query on your data, which is only written for a question you
								ask in chat. Ask {outcome.skipped!.length === 1 ? 'it' : 'them'}{' '}
								there; the dashboard keeps the tiles above.
							</p>
							<ul className={E.genMeta}>
								{outcome.skipped!.map((x) => (
									<li key={x.question}>{x.question}</li>
								))}
							</ul>
							<div className={E.composerActions}>
								<button
									type="button"
									className={E.limeBtn}
									onClick={() => onCreated(outcome.id)}
								>
									Open the dashboard
								</button>
								<a className={E.ghostBtn} href="/chat">
									✦ Ask in chat
								</a>
							</div>
						</div>
					) : (
						<>
							<h2 className={E.composerTitle}>
								{questions ? 'A few questions first' : 'What should it show?'}
							</h2>
							{questions && !busy && (
								<div
									className={E.interview}
									role="group"
									aria-label="Questions about your dashboard"
								>
									<p className={E.genMeta}>
										“{prompt.trim()}” — answer what applies; anything you skip
										is left to the agent.
									</p>
									{questions.map((q, i) => (
										<fieldset key={q.question} className={E.interviewQ}>
											<legend>{q.question}</legend>
											<div className={E.composerExamples}>
												{q.options.map((o) => (
													<button
														key={o}
														type="button"
														className={
															(picks[i] ?? []).includes(o)
																? E.exampleChipOn
																: E.exampleChip
														}
														aria-pressed={(picks[i] ?? []).includes(o)}
														onClick={() => pick(i, q, o)}
													>
														{o}
													</button>
												))}
											</div>
											<input
												className={E.interviewOther}
												placeholder="Or in your own words"
												value={other[i] ?? ''}
												onChange={(e) =>
													setOther((x) => ({ ...x, [i]: e.target.value }))
												}
												aria-label={`Your own answer: ${q.question}`}
											/>
										</fieldset>
									))}
								</div>
							)}
							{!questions && (
								<textarea
									className={E.composerInput}
									rows={3}
									placeholder={
										examples[0]
											? `e.g. ${examples[0]}`
											: 'Describe what the dashboard should show'
									}
									value={prompt}
									onChange={(e) => setPrompt(e.target.value)}
									onKeyDown={(e) => {
										if (e.key === 'Enter' && (e.metaKey || e.ctrlKey))
											void submit();
									}}
									disabled={busy}
									autoFocus
									aria-label="What should the dashboard show"
								/>
							)}
							{!busy && !questions && (
								<div className={E.composerExamples}>
									{(sugg?.items ?? []).map((x) => (
										<button
											key={x.title}
											type="button"
											className={E.exampleChip}
											title={x.why}
											onClick={() => setPrompt(x.prompt)}
										>
											<b>{x.title}</b> · {x.prompt}
										</button>
									))}
									{(!sugg || sugg.items.length === 0) &&
										examples.map((ex) => (
											<button
												key={ex}
												type="button"
												className={E.exampleChip}
												onClick={() => setPrompt(ex)}
											>
												{ex}
											</button>
										))}
									{sugg?.status !== 'off' && (
										<button
											type="button"
											className={E.exampleChip}
											onClick={() => void refresh()}
											disabled={sugg?.status === 'running'}
											aria-label="Suggest other dashboards for me"
											title="Suggest other dashboards, from your function, tasks and recent questions"
										>
											{sugg?.status === 'running'
												? 'Finding dashboards for you…'
												: '↻ Other suggestions'}
										</button>
									)}
								</div>
							)}
							{error && <p className={E.modalError}>{error}</p>}
							<div className={E.composerActions}>
								<button
									type="button"
									className={E.limeBtn}
									onClick={submit}
									disabled={!prompt.trim() || busy || asking}
								>
									{busy || asking ? <span className={E.spin} /> : '✦'}{' '}
									{busy
										? 'Composing…'
										: asking
											? 'Thinking of questions…'
											: 'Compose'}
								</button>
								{questions && !busy && (
									<button
										type="button"
										className={E.ghostBtn}
										onClick={() => void compose([])}
									>
										Skip questions
									</button>
								)}
								{questions && !busy && (
									<button
										type="button"
										className={E.ghostBtn}
										onClick={() => setQuestions(null)}
									>
										Back
									</button>
								)}
								<button
									type="button"
									className={E.ghostBtn}
									onClick={onClose}
									disabled={busy}
								>
									Cancel
								</button>
								{!busy && !questions && (
									<button type="button" className={E.ghostBtn} onClick={onEmpty}>
										Start empty
									</button>
								)}
							</div>
							<p className={E.genMeta}>
								{busy
									? 'The agent picks the tiles from your library that fit. This takes up to a minute.'
									: 'The agent builds the dashboard from your organisation’s tiles that fit. Parts no tile covers are listed for you to ask in chat, where a new query can be written. It types no figures: every chart reads the live data and follows your filters and period.'}
							</p>
						</>
					)}
				</div>
			</div>
		</div>,
		document.body,
	);
}
