'use client';

/* Home: the person's cockpit (spec §3.1) in the soft, Apple-like look. Left: their open work per module and their
   projects. Top: their counts as large dot figures and a timeline of their open work by due date. Two gradient hero
   cards (decisions waiting; the most severe stored AI insight), the Cockpit and "start a workflow", and what the
   agent is preparing now. Then the insight cards and their tasks. Every figure is a row (a
   count, a package's claim, a dashboard row); the rule that counts a figure sits behind its ⓘ. */

import Link from 'next/link';
import { useState } from 'react';
import { FpaCards, FpaFocus, HeadQueueTile } from '@/components/fpa/HomeBlocks';
import { CockpitHost } from './Cockpit';
import { AiHero, DashboardInsightCards, hasFinding, InsightCardView } from './InsightCards';
import {
	MorningBriefCard,
	MorningBriefColumnHead,
	MorningBriefTitle,
	useMorningBrief,
} from './MorningBrief';
import { PrioritizationWidgets } from './PrioritizationColumn';
import { EditWidgetsDialog } from './EditWidgetsDialog';
import { workApi } from './api';
import type { HomeOverview, Insight } from './types';
import { ErrorBox, day, useLoad, MODULE_LABEL } from './ui';
import h$ from '@/components/home/home.module.css';
import { DotNumber } from '@/components/home/DotNumber';
import { WorkspaceBlocks } from './Workspaces';
import { itemTitle } from '@/components/home/titles';

const label = (m: string | null | undefined) =>
	m
		? (MODULE_LABEL[m] ?? (m === 'legacy' ? 'Legacy tasks' : m === 'other' ? 'Other' : m))
		: 'Work';

/** How many cards in a capped column each group shows, in order (the first groups fill the cap first). */
function share(counts: number[], cap: number): number[] {
	let left = cap;
	return counts.map((n) => {
		const k = Math.min(n, left);
		left -= k;
		return k;
	});
}

const CARDS_CAP = 2; // after the hero; "See all" shows the rest
const TASKS_CAP = 4;

/* how far a task is (owner, 12 Nov 2026): its place on the work lifecycle, stated on the line's tooltip —
   1 prepared, 2 being worked on, 3 with a person to review or decide, 4 done */
const STAGE_OF: Record<string, number> = {
	DRAFT: 1,
	READY: 1,
	IN_PROGRESS: 2,
	WAITING_INPUT: 2,
	BLOCKED: 2,
	IN_REVIEW: 3,
	AWAITING_APPROVAL: 3,
	COMPLETED: 4,
	CANCELED: 4,
};
const STAGE_WORD = ['', 'prepared', 'being worked on', 'with you to review or decide', 'done'];
type TaskSort = 'urgency' | 'deadline' | 'project';
function DecisionCard({ i }: { i: Insight }) {
	const rec = i.options.find((o) => o.route_key === i.package.recommendation);
	const ids = [...new Set(i.claims.flatMap((c) => c.evidence))];
	const t = itemTitle(i.title);
	return (
		<InsightCardView
			title={t.subject ? `${t.title} · ${t.subject}` : t.title}
			tag={label(i.module_id)}
			headline={
				rec
					? `Recommended: ${rec.title}`
					: i.package.status === 'INSUFFICIENT_EVIDENCE'
						? 'Not enough evidence yet'
						: 'Prepared for your decision'
			}
			body={i.package.summary}
			evidenceOpen={{
				count: ids.length,
				href: `/home?cockpit=${encodeURIComponent(i.item_id)}&tab=evidence`,
			}}
			expand={{
				label: `Open ${t.title} in Focus mode`,
				href: `/home?cockpit=${encodeURIComponent(i.item_id)}`,
			}}
		/>
	);
}

// an agent run's state in the words of the person it is for
const RUN_WORD: Record<string, string> = {
	READY_FOR_REVIEW: 'Ready for your review',
	COMPLETED: 'Done',
	FAILED: 'Did not finish',
	CANCELLED: 'Cancelled',
	QUEUED: 'Queued',
	RUNNING: 'Working',
	// the run never reported back, and its item was closed meanwhile (work/home.py)
	ITEM_CLOSED: 'Item closed before the agent finished',
};

export function HomeCockpit() {
	const { data: h, error, reload } = useLoad<HomeOverview>(() => workApi.home(), []);
	const brief = useMorningBrief();
	const [allCards, setAllCards] = useState(false);
	// Edit widgets: everyone arranges their own column; the organisation's list is the default
	const [editing, setEditing] = useState(false);
	const [taskSort, setTaskSort] = useState<TaskSort>('urgency');
	const [tasksOpen, setTasksOpen] = useState(false);
	const [agentsOpen, setAgentsOpen] = useState(false);
	// a task is closed until the person opens it with a click (or looks at it with the pointer; owner, 20 Nov 2026)
	const [opened, setOpened] = useState<Record<string, boolean>>({});
	// the decision in focus is no longer on Home (owner, 20 Nov 2026): every prepared decision is an insight card
	const insights = h?.insights ?? [];

	const fpaN = h?.fpa?.needs ? 0 : (h?.fpa?.insight_cards?.length ?? 0);
	const ai = h?.ai_cards ?? [];
	const moves = h?.movement_cards ?? [];
	const others = insights;
	const aiRest = ai.length - (ai.some(hasFinding) ? 1 : 0);
	const cardsTotal = fpaN + aiRest + moves.length + others.length;
	const [nFpa, nAi, nMove, nOther] = share(
		[fpaN, aiRest, moves.length, others.length],
		allCards ? Infinity : CARDS_CAP,
	) as [number, number, number, number];

	// one status everywhere (screen audit 20 Nov 2026): a run still marked running on an item that is done is not
	// "preparing" (the API says so in `active`)
	// the orange hero carries the most severe AI *finding*; an analysis that found nothing is never promoted
	const topAi = ai.find(hasFinding);
	const restAi = ai.filter((c) => c !== topAi);
	// "Start a workflow" opens the wizard that starts them, and counts what that wizard offers (the same
	// /processes/startable rows, split the same way: an FP&A workspace is made with the FP&A wizard)
	const fpaFlows = (h?.startable ?? []).filter(
		(t) => (t as { start_via?: string | null }).start_via === 'fpa_workspace',
	);
	const ownFlows = (h?.startable ?? []).filter(
		(t) => (t as { start_via?: string | null }).start_via !== 'fpa_workspace',
	);
	const fpaStart = !!h?.fpa && fpaFlows.length > 0;
	const startHref = fpaStart ? '/projects?new=1' : '/processes/new';
	const startN = fpaStart ? fpaFlows.length : ownFlows.length;
	// the project (or the loose process) a task belongs to: its name says the cycle ("Forecast cycle · model
	// selection", "FY2027 budget")
	const workContext = (projectId: string | null, processId: string | null): string | null =>
		(projectId && h?.projects.find((p) => p.id === projectId)?.name) ||
		(processId && h?.processes.find((p) => p.id === processId)?.title) ||
		null;
	// an approval prepared as a decision is shown once, as its AI Insights card, not again as a task (screen audit
	// 20 Nov 2026)
	const inCard = new Set(insights.map((x) => x.item_id));
	const inCardN = (h?.priorities ?? []).filter((t) => inCard.has(t.id)).length;
	const tasks = [...(h?.priorities ?? [])]
		.filter((t) => !inCard.has(t.id))
		.sort((a, b) => {
			if (taskSort === 'deadline')
				return (
					(a.due_at ?? '9999').localeCompare(b.due_at ?? '9999') ||
					a.priority - b.priority
				);
			if (taskSort === 'project')
				return (
					(workContext(a.project_id, a.process_id) ?? '~').localeCompare(
						workContext(b.project_id, b.process_id) ?? '~',
					) || a.priority - b.priority
				);
			return (
				a.priority - b.priority || (a.due_at ?? '9999').localeCompare(b.due_at ?? '9999')
			);
		});

	return (
		<div className={h$.page}>
			{error ? (
				<div style={{ padding: 22 }}>
					<ErrorBox error={error} />
				</div>
			) : null}
			{!h && !error && (
				<p className={h$.muted} style={{ padding: 22 }}>
					Loading your work…
				</p>
			)}
			{h && (
				<div className={h$.inner}>
					<div className={h$.cols}>
						<section className={h$.col} aria-labelledby="c-prio">
							<div className={h$.colHead}>
								<h2 id="c-prio" className={h$.colTitle}>
									Prioritization
								</h2>
								<button
									type="button"
									className={`${h$.glassBtn} ${h$.hoverEdit}`}
									title="Open the widget library"
									onClick={() => setEditing(true)}
								>
									Edit widgets
								</button>
							</div>
							<div className={h$.colBody}>
								<PrioritizationWidgets h={h} />
							</div>
						</section>

						<section className={h$.col} aria-labelledby="c-ai">
							<div className={h$.colHead}>
								<MorningBriefTitle id="c-ai" />
								<MorningBriefColumnHead v={brief.v} onRefresh={brief.refresh} />
							</div>
							<div className={h$.colBody}>
								<MorningBriefCard
									v={brief.v}
									error={brief.error}
									onRefresh={brief.refresh}
									onHide={brief.hide}
								/>
								{h.fpa ? <FpaFocus f={h.fpa} /> : null}
							</div>
						</section>

						<section className={h$.col} aria-labelledby="c-cards">
							<div className={h$.colHead}>
								<h2 id="c-cards" className={h$.colTitle}>
									AI Insights
								</h2>
								{cardsTotal > CARDS_CAP ? (
									<button
										type="button"
										className={h$.glassBtn}
										onClick={() => setAllCards((x) => !x)}
									>
										{allCards ? 'Less' : 'See all'}
									</button>
								) : null}
							</div>
							<div className={h$.colBody}>
								{topAi ? <AiHero card={topAi} /> : null}
								<div className={h$.cardsWrap}>
									{h.fpa && nFpa > 0 ? <FpaCards f={h.fpa} limit={nFpa} /> : null}
									{nAi + nMove > 0 ? (
										<DashboardInsightCards
											ai={restAi.slice(0, nAi)}
											movement={moves.slice(0, nMove)}
										/>
									) : null}
									{others.slice(0, nOther).map((x) => (
										<DecisionCard key={x.item_id} i={x} />
									))}
								</div>
								{cardsTotal === 0 ? (
									<p className={h$.muted}>No insights yet.</p>
								) : null}
							</div>
						</section>

						<section className={h$.col} aria-labelledby="c-tasks">
							<div className={h$.colHead}>
								<h2 id="c-tasks" className={h$.colTitle}>
									Workspaces and Tasks
								</h2>
								{tasks.length ? (
									<select
										className={h$.taskSort}
										value={taskSort}
										onChange={(e) => setTaskSort(e.target.value as TaskSort)}
										aria-label="Sort tasks"
									>
										<option value="urgency">Urgency</option>
										<option value="deadline">Deadline</option>
										<option value="project">Project</option>
									</select>
								) : null}
							</div>
							<div className={h$.colBody}>
								<WorkspaceBlocks h={h} startHref={startHref} startN={startN} />
								{/* the tasks as a tab under the workspaces (owner, 18 Nov 2026): set in from the left,
								    folding open and shut on a spring */}
								{tasks.length ? (
									<div
										className={`${h$.taskTab} ${tasksOpen ? '' : h$.taskTabShut}`}
										aria-labelledby="c-tasklist"
									>
										<div className={h$.taskTabHead}>
											<button
												type="button"
												id="c-tasklist"
												className={h$.taskTabToggle}
												aria-expanded={tasksOpen}
												aria-controls="c-tasklist-body"
												onClick={() => {
													setTasksOpen((x) => !x);
													setOpened({});
												}}
											>
												<span className={h$.taskTabChev} aria-hidden="true">
													<svg
														width="12"
														height="12"
														viewBox="0 0 12 12"
														fill="none"
													>
														<path
															d="M3 4.5 6 7.5 9 4.5"
															stroke="currentColor"
															strokeWidth="1.6"
															strokeLinecap="round"
															strokeLinejoin="round"
														/>
													</svg>
												</span>
												Tasks
												<DotNumber
													value={tasks.length}
													size={14}
													className={h$.taskTabDots}
												/>
											</button>
										</div>
										<div className={h$.taskTabBody} id="c-tasklist-body">
											<div className={h$.taskTabInner}>
												{h.fpa ? <HeadQueueTile f={h.fpa} /> : null}
												{tasks.slice(0, TASKS_CAP).map((t, i) => {
													const tt = itemTitle(t.title);
													const where = workContext(
														t.project_id,
														t.process_id,
													);
													const closed = !(opened[t.id] ?? false);
													const st = STAGE_OF[t.state] ?? 1;
													return (
														<div
															key={t.id}
															className={`${h$.card} ${closed ? h$.taskShut : ''}`}
														>
															<button
																type="button"
																className={h$.taskFold}
																aria-expanded={!closed}
																aria-label={
																	closed
																		? 'Show the task'
																		: 'Fold the task'
																}
																onClick={() =>
																	setOpened((m) => ({
																		...m,
																		[t.id]: closed,
																	}))
																}
															>
																<svg
																	width="12"
																	height="12"
																	viewBox="0 0 12 12"
																	fill="none"
																	aria-hidden="true"
																	style={{
																		display: 'block',
																		margin: 'auto',
																		transform: closed
																			? undefined
																			: 'rotate(180deg)',
																		transition:
																			'transform 0.35s cubic-bezier(0.32,0.72,0,1)',
																	}}
																>
																	<path
																		d="M3 4.5 6 7.5 9 4.5"
																		stroke="currentColor"
																		strokeWidth="1.6"
																		strokeLinecap="round"
																		strokeLinejoin="round"
																	/>
																</svg>
															</button>
															<span className={h$.taskChips}>
																{t.priority === 1 ? (
																	<span className={h$.pillLime}>
																		Urgent
																	</span>
																) : t.priority === 2 ? (
																	<span className={h$.pillLime}>
																		High
																	</span>
																) : t.state ===
																  'AWAITING_APPROVAL' ? (
																	<span className={h$.chipSoft}>
																		Decision
																	</span>
																) : (
																	<span className={h$.chipSoft}>
																		{label(t.module_id)}
																	</span>
																)}
																{where ? (
																	<span
																		className={h$.pillOrange}
																		title={where}
																		data-no-translate
																	>
																		{where}
																	</span>
																) : null}
															</span>
															<p
																className={h$.taskTitle}
																data-no-translate
															>
																{tt.title}
																{tt.subject &&
																tt.subject !== where ? (
																	<span className={h$.muted}>
																		{' · '}
																		{tt.subject}
																	</span>
																) : null}
															</p>
															<span
																className={h$.taskTrack}
																title={`${t.state_label}: ${STAGE_WORD[st]} (step ${st} of 4 of the work)`}
																aria-label={`${t.state_label}: step ${st} of 4`}
															>
																<i />
																<span>
																	<b
																		style={{
																			width: `${((st - 1) / 3) * 100}%`,
																		}}
																	/>
																</span>
																<em
																	className={
																		st === 4
																			? h$.taskTrackDone
																			: ''
																	}
																/>
															</span>
															<span className={h$.taskFoot}>
																<span>
																	{t.due_at
																		? `Due ${day(t.due_at)}`
																		: t.state_label}
																</span>
																<Link
																	href={
																		t.legacy
																			? t.legacy.open
																			: `/home?cockpit=${encodeURIComponent(t.id)}`
																	}
																	className={
																		i === 0
																			? h$.solidBtn
																			: h$.glassBtn
																	}
																	scroll={false}
																>
																	Open
																</Link>
															</span>
														</div>
													);
												})}
												{inCardN > 0 ? (
													<p className={h$.muted}>
														{inCardN === 1
															? '1 decision is'
															: `${inCardN} decisions are`}{' '}
														under AI Insights.
													</p>
												) : null}
												{h.counts.open > TASKS_CAP && (
													<Link href="/work" className={h$.link}>
														All {h.counts.open} open items in Work
													</Link>
												)}
											</div>
										</div>
									</div>
								) : null}
								{/* the agents' work for the person (owner, 20 Nov 2026: "a section with Agent tasks, folded like Tasks"):
								    what an agent prepares or makes for them, a long job (a deck, a pack) included, each with its
								    state in words and a link; a moving bar only while an agent is really working */}
								{(h.agent_runs ?? []).length ? (
									<div
										className={`${h$.taskTab} ${agentsOpen ? '' : h$.taskTabShut}`}
										aria-labelledby="c-agentlist"
									>
										<div className={h$.taskTabHead}>
											<button
												type="button"
												id="c-agentlist"
												className={h$.taskTabToggle}
												aria-expanded={agentsOpen}
												aria-controls="c-agentlist-body"
												onClick={() => setAgentsOpen((x) => !x)}
											>
												<span className={h$.taskTabChev} aria-hidden="true">
													⌄
												</span>
												Agent tasks
												<DotNumber
													value={(h.agent_runs ?? []).length}
													size={14}
													className={h$.taskTabDots}
												/>
											</button>
										</div>
										<div className={h$.taskTabBody} id="c-agentlist-body">
											<div className={h$.taskTabInner}>
												{(h.agent_runs ?? [])
													.slice(0, TASKS_CAP)
													.map((r) => {
														const busy = ['QUEUED', 'RUNNING'].includes(
															r.run_state,
														);
														return (
															<div
																key={`${r.item_id}-${r.run_state}`}
																className={h$.card}
															>
																<p
																	className={h$.taskTitle}
																	data-no-translate
																>
																	{itemTitle(r.title).title}
																</p>
																{busy ? (
																	<span
																		className={h$.agentBusy}
																		role="progressbar"
																		aria-label="An agent is working"
																	>
																		<i />
																	</span>
																) : null}
																<span className={h$.taskFoot}>
																	<span className={h$.chipSoft}>
																		{RUN_WORD[r.run_state] ??
																			r.run_state
																				.toLowerCase()
																				.replace(/_/g, ' ')}
																	</span>
																	<Link
																		href={`/home?cockpit=${encodeURIComponent(r.item_id)}`}
																		className={h$.glassBtn}
																		scroll={false}
																	>
																		{r.run_state ===
																		'READY_FOR_REVIEW'
																			? 'Review'
																			: 'Open'}
																	</Link>
																</span>
															</div>
														);
													})}
												{(h.agent_runs ?? []).length > TASKS_CAP ? (
													<Link href="/work" className={h$.link}>
														All agent tasks in Work
													</Link>
												) : null}
											</div>
										</div>
									</div>
								) : null}
							</div>
						</section>
					</div>
				</div>
			)}
			<CockpitHost onChanged={reload} />
			{editing && h ? (
				<EditWidgetsDialog h={h} onClose={() => setEditing(false)} onSaved={reload} />
			) : null}
		</div>
	);
}
