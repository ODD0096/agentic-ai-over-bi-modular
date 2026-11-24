// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { type ReactNode, useEffect, useRef, useState } from 'react';
import { AgentAvatar, DEFAULT_AGENT_LOOK } from '@/components/personal/agents';
import type { AnswerJudgement, SidekickInfo, TeamAgent, TeamSubtask, ToolStepEvent } from '@/types/chat';
import S from './agentWorkspace.module.css';
import { GLASS, INK_PILL } from './glass';
import { StepIcon } from './SidekickSteps';
import { plainError } from '@/lib/failText';

/* The AI workspace beside the chat (product owner, 19 Nov 2026): the Chief of Staff on top, the team agents it chose
   below, each with its task, state, tokens and tools, and its sub-tasks one under the other — never more than four
   in view, the rest by scrolling. "Detail" shows one agent's plan, workbench (its queries) and answer, with the
   compiled answers of all agents on top. "Chief of Staff" shows what the lead did with the agents' answers — its own
   checks after the team returned — and the answer judge's verdict (LLM as a judge, a different model from the writer:
   a fixed rubric and how each agent's answer was used; owner, 19 Nov 2026). Every figure on it comes from the agents'
   own tool results. */

const MODEL = 'Sonnet 5.5';

// status as the pill tags of Home: grey for what is settled, the ink pill for what is active, red tint for a failure
const STATE: Record<TeamAgent['status'], { label: string; tone: string }> = {
	selected: { label: 'Selected', tone: 'bg-black/[0.05] text-[var(--ff-fg-muted)] dark:bg-white/10' },
	working: { label: 'Working', tone: INK_PILL },
	done: { label: 'Done', tone: 'bg-black/[0.05] text-[var(--ff-fg)] dark:bg-white/10' },
	failed: { label: 'Failed', tone: 'bg-[#fdecec] text-[#b42318] dark:bg-[#3a1a18] dark:text-[#ff9a90]' },
};

const SUB: Record<TeamSubtask['status'], string> = { pending: 'Pending', working: 'In progress', done: 'Complete' };

const Chip = ({ status }: { status: TeamAgent['status'] }) => (
	<span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${STATE[status].tone}`}>
		{STATE[status].label}
	</span>
);

const Progress = ({ value }: { value: number }) => (
	<div className="h-1 w-full overflow-hidden rounded-full bg-[var(--ff-surface-2)]" aria-hidden>
		<div className="h-full rounded-full bg-[var(--ff-accent)]" style={{ width: `${Math.round(Math.min(1, Math.max(0, value)) * 100)}%` }} />
	</div>
);

const doneShare = (a: TeamAgent) =>
	a.subtasks.length ? a.subtasks.filter((s) => s.status === 'done').length / a.subtasks.length : a.status === 'done' ? 1 : 0;

const tokens = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n));

/** The sub-tasks under an agent, hanging under it as a tree. Once the agent has finished, a sub-task it did not
    report as done is "Not reached", not still pending. */
const Subtasks = ({ items, finished }: { items: TeamSubtask[]; finished: boolean }) =>
	items.length === 0 ? null : (
		<ol className={S.tree} aria-label="Sub-tasks">
			{items.map((s) => (
				<li key={s.index} className={`${S.branch} ${S.glass} ${S.small} px-3 py-2.5 ${finished && s.status !== 'done' ? 'opacity-60' : ''}`}>
					<div className="flex items-start gap-2">
						<span className={`mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md text-[11px] font-semibold ${S.badge}`}>
							{s.index}
						</span>
						<span className="min-w-0 flex-1 text-xs font-medium leading-snug">{s.title}</span>
						{s.status === 'done' && (
							<span className={`inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${S.check}`} aria-label="Complete">✓</span>
						)}
						{s.status === 'working' && !finished && <span className={`mt-1 ${S.spinner}`} aria-label="In progress" />}
					</div>
					<p className="mt-1 text-[11px] text-secondary">{finished && s.status !== 'done' ? 'Not reached' : SUB[s.status]}{s.result ? ` · ${s.result}` : ''}</p>
				</li>
			))}
		</ol>
	);

const TONES = ['data_config', 'planning_forecasting', 'scenario_planning', 'variance_commentary', 'budget_control',
	'management_reporting'] as const;
// the agent's colour class: its own, or the neutral one for an agent outside the six (a module's agent)
const tone = (id: string) => `${S.agent} ${(TONES as readonly string[]).includes(id) ? S[id] : ''}`;

/** The avatar in its loading ring: turning while the agent works, full once done, red when it failed. */
const Ring = ({ status, children }: { status: TeamAgent['status']; children: ReactNode }) => (
	<span className={`${S.ring} ${status === 'working' ? S.ringWorking : status === 'done' ? S.ringDone : status === 'failed' ? S.ringFailed : ''}`}>
		{children}
	</span>
);

/** The state as a glass chip: a small spinner while working, a green tick when done. */
const StateChip = ({ status }: { status: TeamAgent['status'] }) => (
	<span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${status === 'working' ? S.chipWorking : status === 'done' ? S.chipDone : STATE[status].tone}`}>
		{status === 'working' && <span className={S.spinner} aria-hidden />}
		{status === 'done' && <span aria-hidden>✓</span>}
		{STATE[status].label}
	</span>
);

const plainText = (t: string) => t.replace(/\*\*/g, '');

// why the Chief of Staff called this agent instead of using its own tools (owner, 20 Nov 2026)
const WHY: Record<string, string> = { method: 'Its own method', parallel: 'Work in parallel', volume: 'A lot of data' };

const seconds = (ms: number) => (ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : ms ? `${ms} ms` : '—');

const AgentCard = ({ a, onOpen, order }: { a: TeamAgent; onOpen: () => void; order: number }) => (
	<div className={`${S.col} ${tone(a.id)} flex flex-col ${S.rise}`} style={{ animationDelay: `${order * 90}ms` }}>
		<div className={`${S.glass} ${S.colour} ${S.tile} p-4 text-left`} tabIndex={0} role="group" aria-label={a.name}>
			<div className="flex items-center gap-2.5">
				<Ring status={a.status}><AgentAvatar look={{ kind: 'figure', id: a.figure }} size={34} /></Ring>
				<span className="min-w-0 text-sm font-semibold leading-tight">{a.name}</span>
			</div>
			<div className="mt-2 flex flex-wrap items-center gap-1.5">
				<span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${S.onColour}`}>
					{a.status === 'working' && <span className={S.spinner} aria-hidden />}
					{a.status === 'done' && <span aria-hidden>✓</span>}
					{STATE[a.status].label}
				</span>
				<span className="text-[11px] text-white/85">{MODEL}</span>
				{a.why && WHY[a.why] && (
					<span className="text-[11px] text-white/85" title={a.why_detail || undefined}>· {WHY[a.why]}</span>
				)}
			</div>
			<p className="mt-2 line-clamp-2 text-xs text-white/95">{a.status === 'done' && a.summary ? plainText(a.summary) : a.task}</p>
			<div className="mt-2.5 flex items-center gap-2">
				<div className={`h-1.5 w-full overflow-hidden rounded-full ${S.track}`} aria-hidden>
					<div className={`h-full rounded-full ${S.fill}`} style={{ width: `${Math.max(4, Math.round(doneShare(a) * 100))}%` }} />
				</div>
				<span className="shrink-0 text-[11px] tabular-nums text-white/85">{a.tokens ? `≈${tokens(a.tokens)} tokens` : ''}</span>
			</div>
			{a.tools.length > 0 && (
				<div className="mt-2.5 flex flex-wrap gap-1">
					{a.tools.map((t) => (
						<span key={t} className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${S.onColour}`}>{t}</span>
					))}
				</div>
			)}
			{/* the details open on hover or focus */}
			<div className={S.reveal}>
				<div>
					<div className="mt-3 space-y-2.5 border-t border-white/30 pt-3">
						<p className="text-xs font-medium">{a.task}</p>
						{a.why && WHY[a.why] && (
							<p className="text-xs text-white/90"><b>Why an agent:</b> {WHY[a.why].toLowerCase()}{a.why_detail ? ` — ${a.why_detail}` : ''}</p>
						)}
						<div className={S.facts}>
							<div><p className="text-[10px] uppercase tracking-wide text-white/75">Time</p><p className="text-sm font-semibold tabular-nums">{seconds(a.ms)}</p></div>
							<div><p className="text-[10px] uppercase tracking-wide text-white/75">Tokens</p><p className="text-sm font-semibold tabular-nums">{a.tokens ? `≈${tokens(a.tokens)}` : '—'}</p></div>
							<div><p className="text-[10px] uppercase tracking-wide text-white/75">Sub-tasks</p><p className="text-sm font-semibold tabular-nums">{a.subtasks.filter((x) => x.status === 'done').length} / {a.subtasks.length}</p></div>
						</div>
						{a.summary && <p className="whitespace-pre-wrap text-xs leading-relaxed text-white/95">{plainText(a.summary).slice(0, 600)}</p>}
						<button type="button" onClick={onOpen} className={`${S.openBtn} ${S.onColour}`}>Open plan, query and result</button>
					</div>
				</div>
			</div>
		</div>
		<Subtasks items={a.subtasks} finished={a.status === 'done' || a.status === 'failed'} />
	</div>
);

/** What the Chief of Staff did itself, beside its team: its own tool steps and the answer it compiled. */
export type LeadWork = { steps: ToolStepEvent[]; answer: string };

const Lead = ({ team, live, onOpen, lead, verdict }: {
	team: TeamAgent[];
	live: boolean;
	onOpen?: () => void;
	lead?: LeadWork;
	verdict?: AnswerJudgement | null;
}) => {
	const working = team.find((a) => a.status === 'working');
	const text = live ? (working ? `Watching ${working.name}` : 'Selecting and briefing the agents') : 'Answer compiled and checked';
	const total = team.reduce((n, a) => n + (a.tokens || 0), 0);
	const ms = Math.max(0, ...team.map((a) => a.ms || 0));
	return (
		<div className={`${S.glass} ${S.lead} ${S.tile} ${S.rise} mx-auto w-full max-w-md p-4`} tabIndex={0} role="group" aria-label="Chief of Staff">
			<div className="flex items-center gap-2.5">
				<Ring status={live ? 'working' : 'done'}><AgentAvatar look={DEFAULT_AGENT_LOOK} size={36} /></Ring>
				<div className="min-w-0">
					<p className="text-sm font-semibold">Chief of Staff</p>
					<p className="text-[11px] text-secondary">{MODEL} · lead</p>
				</div>
				<span className="ms-auto"><StateChip status={live ? 'working' : 'done'} /></span>
			</div>
			<p className="mt-2 text-xs">
				{text}
				{verdict && <> · <Verdict v={verdict} /></>}
			</p>
			<div className="mt-2.5 flex items-center gap-2">
				<div className={`h-1.5 w-full overflow-hidden rounded-full ${S.track}`} aria-hidden>
					<div className={`h-full rounded-full ${S.fill}`}
						style={{ width: `${Math.max(4, Math.round((team.length ? team.filter((a) => a.status === 'done').length / team.length : 0) * 100))}%` }} />
				</div>
				<span className="shrink-0 text-[11px] tabular-nums text-secondary">{total ? `≈${tokens(total)} tokens` : ''}</span>
			</div>
			{/* the details open on hover or focus: what it briefed, what it did itself, what it compiled */}
			<div className={S.reveal}>
				<div>
					<div className="mt-3 space-y-2.5 border-t border-black/10 pt-3 dark:border-white/10">
						<div className={S.facts}>
							<div><p className="text-[10px] uppercase tracking-wide text-secondary">Agents</p><p className="text-sm font-semibold tabular-nums">{team.length}</p></div>
							<div><p className="text-[10px] uppercase tracking-wide text-secondary">Own steps</p><p className="text-sm font-semibold tabular-nums">{lead ? lead.steps.length : '—'}</p></div>
							<div><p className="text-[10px] uppercase tracking-wide text-secondary">Longest agent</p><p className="text-sm font-semibold tabular-nums">{seconds(ms)}</p></div>
						</div>
						<ul className="space-y-1 text-xs">
							{team.map((t) => (
								<li key={t.id} className="flex gap-1.5"><span>{t.status === 'done' ? '✓' : t.status === 'failed' ? '✕' : '○'}</span>
									<span className="min-w-0"><b>{t.name.replace(/ Agent$/, '')}</b> · {plainText(t.summary || t.task).slice(0, 110)}</span></li>
							))}
						</ul>
						{lead?.answer && <p className="line-clamp-3 text-xs text-secondary">{plainText(lead.answer)}</p>}
						{onOpen && (
							<button type="button" onClick={onOpen} className={`${S.openBtn} ${INK_PILL}`}>Open what it did</button>
						)}
					</div>
				</div>
			</div>
		</div>
	);
};

const USE: Record<AnswerJudgement['agents'][number]['use'], { label: string; tone: string }> = {
	used: { label: 'Used', tone: 'bg-[var(--ff-ok-soft)] text-[var(--ff-ok-text)]' },
	partly: { label: 'Partly used', tone: 'bg-[var(--ff-warn-soft)] text-[var(--ff-warn-text)]' },
	not_used: {
		label: 'Not used',
		tone: 'bg-black/[0.05] text-[var(--ff-fg-muted)] dark:bg-white/10',
	},
	contradicted: {
		label: 'Contradicted',
		tone: 'bg-[var(--ff-bad-soft)] text-[var(--ff-bad-text)]',
	},
	not_judged: {
		label: 'Not judged',
		tone: 'bg-black/[0.05] text-[var(--ff-fg-muted)] dark:bg-white/10',
	},
};

const Verdict = ({ v }: { v: AnswerJudgement }) => (
	<span
		className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${v.verdict === 'pass' ? 'bg-[var(--ff-ok-soft)] text-[var(--ff-ok-text)]' : 'bg-[var(--ff-warn-soft)] text-[var(--ff-warn-text)]'}`}
	>
		{v.verdict === 'pass' ? 'Judge: pass' : 'Judge: review'} · {v.mean.toFixed(1)}/5
	</span>
);

type JudgeState = {
	v: AnswerJudgement | null;
	busy: boolean;
	error: string | null;
	run: (again?: boolean) => void;
};

/** The answer judge for one stored answer: its stored verdict, else judged once when the answer is finished. */
const useJudge = (
	messageId: string | null | undefined,
	stored: AnswerJudgement | undefined,
	ready: boolean,
): JudgeState => {
	const [v, setV] = useState<AnswerJudgement | null>(stored ?? null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const asked = useRef<string | null>(null);
	const run = (again = false) => {
		if (!messageId) return;
		setBusy(true);
		setError(null);
		fetch(`/api/chat/sidekick/messages/${encodeURIComponent(messageId)}/judge`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ again }),
		})
			.then(async (r) => {
				const body = await r.json().catch(() => ({}));
				if (!r.ok) throw new Error(body.detail ?? 'The judge could not grade this answer.');
				setV(body as AnswerJudgement);
			})
			.catch((e: Error) => setError(plainError(e)))
			.finally(() => setBusy(false));
	};
	useEffect(() => {
		if (!ready || !messageId || stored || asked.current === messageId) return;
		asked.current = messageId;
		run();
		// eslint-disable-next-line react-hooks/exhaustive-deps -- judge each finished answer once
	}, [ready, messageId, stored]);
	return { v, busy, error, run };
};

/** What the Chief of Staff did with its team's answers, and the judge's verdict on it. */
const LeadView = ({
	team,
	info,
	live,
	judge,
}: {
	team: TeamAgent[];
	info?: SidekickInfo;
	live: boolean;
	judge: JudgeState;
}) => {
	const lead = (info?.steps ?? []).filter((s) => !s.agent);
	const at = lead.findIndex((s) => s.tool === 'call_agents');
	const own = at >= 0 ? lead.slice(at + 1) : [];
	const { v, busy, error, run } = judge;
	const usedBy = (id: string) => v?.agents.find((x) => x.agent === id);
	return (
		<div className="flex flex-col gap-4">
			<section aria-label="What the Chief of Staff did with the answers">
				<p className="mb-1.5 text-xs font-medium">
					What the Chief of Staff did with each answer
				</p>
				<ul
					className="grid gap-2"
					style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))' }}
				>
					{team.map((a) => {
						const u = usedBy(a.id);
						return (
							<li key={a.id} className={`${GLASS} p-3`}>
								<div className="flex items-center gap-2">
									<AgentAvatar
										look={{ kind: 'figure', id: a.figure }}
										size={26}
									/>
									<span className="min-w-0 flex-1 truncate text-xs font-medium">
										{a.name}
									</span>
									{u && (
										<span
											className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${USE[u.use].tone}`}
										>
											{USE[u.use].label}
										</span>
									)}
								</div>
								<p className="mt-2 line-clamp-4 text-[11px] text-secondary">
									{(a.summary || a.task).replace(/\*\*/g, '')}
								</p>
								<p className="mt-2 border-t border-[var(--ff-border-subtle)] pt-2 text-[11px]">
									{u
										? u.how
										: live
											? 'The lead uses this answer once the team is done.'
											: busy
												? 'The judge is reading this answer…'
												: 'Not judged yet.'}
								</p>
							</li>
						);
					})}
				</ul>
			</section>
			<section aria-label="The Chief of Staff's own checks">
				<p className="mb-1.5 text-xs font-medium">Its own checks after the team returned</p>
				{live ? (
					<p className="text-xs text-secondary">Shown once the answer is compiled.</p>
				) : own.length === 0 ? (
					<p className="text-xs text-secondary">
						None: it wrote the answer from the team&apos;s answers.
					</p>
				) : (
					<ul className="space-y-1.5">
						{own.map((s) => (
							<li key={s.id} className="flex items-center gap-2 text-xs">
								<StepIcon name={s.icon} className="h-3.5 w-3.5" /> {s.label}
								<span className="ms-auto text-[11px] text-secondary">
									{s.status}
								</span>
							</li>
						))}
					</ul>
				)}
			</section>
			<section aria-label="LLM as a judge" className={`${GLASS} p-4`}>
				<div className="flex flex-wrap items-center gap-2">
					<p className="text-sm font-medium">LLM as a judge</p>
					{v && <Verdict v={v} />}
					<span className="ms-auto" />
					{!live && (
						<button
							type="button"
							disabled={busy || (!info?.message_id && !v)}
							onClick={() => run(Boolean(v))}
							className="rounded-full border border-[var(--ff-border-subtle)] px-3 py-1 text-xs disabled:opacity-50"
						>
							{busy ? 'Judging…' : v ? 'Judge again' : 'Judge this answer'}
						</button>
					)}
				</div>
				{live && (
					<p className="mt-2 text-xs text-secondary">
						The judge grades the answer once it is compiled.
					</p>
				)}
				{error && <p className="mt-2 text-xs text-[var(--ff-bad-text)]">{error}</p>}
				{v && (
					<>
						<ul className="mt-3 space-y-2" aria-label="Judge scores">
							{v.scores.map((x) => (
								<li key={x.criterion}>
									<div className="flex items-center gap-2 text-xs">
										<span className="min-w-0 flex-1 font-medium">
											{x.criterion}
										</span>
										<span className="font-semibold tabular-nums">
											{x.score}/5
										</span>
									</div>
									<Progress value={x.score / 5} />
									<p className="mt-1 text-[11px] text-secondary">{x.reason}</p>
								</li>
							))}
						</ul>
						{v.issues.length > 0 && (
							<div className="mt-3">
								<p className="text-xs font-medium">What to improve</p>
								<ul className="mt-1 list-disc ps-4 text-[11px]">
									{v.issues.map((i) => (
										<li key={i}>{i}</li>
									))}
								</ul>
							</div>
						)}
						<p className="mt-3 text-[11px] text-secondary">
							{v.model}. Passes when {v.pass_rule}. The figures themselves are checked
							against the data in code.
						</p>
					</>
				)}
			</section>
		</div>
	);
};

const Steps = ({ steps }: { steps: ToolStepEvent[] }) =>
	steps.length === 0 ? (
		<p className="text-xs text-secondary">No tool calls yet.</p>
	) : (
		<ul className="space-y-2">
			{steps.map((s) => (
				<li key={s.id} className="rounded-2xl border border-white/80 bg-white/70 p-2.5 dark:border-white/10 dark:bg-white/5">
					<p className="flex items-center gap-2 text-xs"><StepIcon name={s.icon} className="h-3.5 w-3.5" /> {s.label}
						<span className="ms-auto text-[11px] text-secondary">{s.status}</span></p>
					{s.detail && (
						<pre className="mt-1.5 max-h-40 overflow-auto whitespace-pre-wrap rounded-xl bg-black/[0.04] p-2 font-mono text-[11px] dark:bg-white/5">{s.detail}</pre>
					)}
				</li>
			))}
		</ul>
	);

/** The agents to pick from in Detail. */
const Members = ({ team, picked, onPick }: { team: TeamAgent[]; picked: string; onPick: (id: string) => void }) => (
	<ul className="flex gap-2 overflow-x-auto md:flex-col" aria-label="Agents">
		{team.map((t) => (
			<li key={t.id}>
				<button type="button" onClick={() => onPick(t.id)}
					className={`flex w-full items-center gap-2 rounded-xl px-2 py-1.5 text-left text-xs ${t.id === picked ? 'bg-white/70 dark:bg-white/10' : ''}`}>
					<span>{t.status === 'done' ? '✓' : t.status === 'failed' ? '✕' : '○'}</span>
					<AgentAvatar look={{ kind: 'figure', id: t.figure }} size={22} />
					<span className="min-w-0 truncate">{t.name}</span>
				</button>
			</li>
		))}
	</ul>
);

const Detail = ({ team, picked, onPick }: { team: TeamAgent[]; picked: string; onPick: (id: string) => void }) => {
	const a = team.find((x) => x.id === picked) ?? team[0];
	return (
		<div className="flex flex-col gap-3">
			<section aria-label="Answer compilation">
				<p className="mb-1.5 text-xs font-medium">Answer compilation</p>
				<div className="flex gap-2 overflow-x-auto pb-1">
					{team.map((t) => (
						<button key={t.id} type="button" onClick={() => onPick(t.id)}
							className={`w-48 shrink-0 rounded-lg border p-2 text-left ${t.id === a?.id ? 'border-[var(--ff-accent-border)]' : 'border-[var(--ff-border-subtle)]'}`}>
							<div className="flex items-center justify-between gap-1">
								<span className="truncate text-xs font-medium">{t.name.replace(/ Agent$/, '')}</span>
								<Chip status={t.status} />
							</div>
							<p className="mt-1 line-clamp-4 text-[11px] text-secondary">{plainText(t.summary || t.task)}</p>
						</button>
					))}
				</div>
			</section>
			{a && (
				<div className="grid gap-3 md:grid-cols-[11rem_minmax(0,1fr)]">
					<Members team={team} picked={a.id} onPick={onPick} />
					<div className="min-w-0 space-y-3">
						<p className="text-sm font-medium">{a.task}</p>
						<section>
							<p className="mb-1 text-xs font-medium">Plan</p>
							<ul className="space-y-1">
								{a.subtasks.map((s) => (
									<li key={s.index} className="flex items-center gap-2 text-xs">
										<span className={s.status === 'done' ? 'text-[var(--ff-accent-text)]' : 'text-secondary'}>{s.status === 'done' ? '✓' : '○'}</span>
										<span className={s.status === 'done' ? 'text-secondary line-through' : ''}>{s.title}</span>
									</li>
								))}
							</ul>
						</section>
						<section>
							<p className="mb-1 text-xs font-medium">Workbench</p>
							<Steps steps={a.steps} />
						</section>
						{a.summary && (
							<section>
								<p className="mb-1 text-xs font-medium">Agent answer</p>
								<p className="whitespace-pre-wrap text-xs">{plainText(a.summary)}</p>
							</section>
						)}
					</div>
				</div>
			)}
		</div>
	);
};

export const AgentWorkspace = ({ team, live, onClose, info, messageId }: {
	team: TeamAgent[];
	live: boolean;
	onClose?: () => void;
	/** the finished answer's Sidekick info: the lead's own steps and the stored verdict */
	info?: SidekickInfo;
	/** the stored answer the judge grades */
	messageId?: string | null;
}) => {
	const [tab, setTab] = useState<'tree' | 'detail' | 'lead'>('tree');
	const judge = useJudge(messageId, info?.judge, !live && Boolean(messageId));
	const lead: LeadWork | undefined = info
		? { steps: (info.steps ?? []).filter((st) => !st.agent), answer: '' }
		: undefined;
	const [picked, setPicked] = useState<string>('');
	const status = live
		? team.some((a) => a.status === 'working') ? 'Agents working in parallel' : 'Briefing the agents'
		: 'All agents finished · answer compiled';
	// a section, not an aside: the chat's global `.ff-chat aside` rule paints every aside with a white surface
	return (
		<section className="flex h-full min-h-0 flex-col bg-transparent" aria-label="AI workspace">
			<header className="flex flex-wrap items-center gap-2 px-4 py-3">
				<StepIcon name="users" />
				<p className="text-sm font-medium">AI workspace</p>
				<p className="hidden truncate text-xs text-secondary sm:block">{status}</p>
				<span className="ms-auto" />
				<div className={`${GLASS} flex rounded-full p-0.5 text-xs`} role="tablist">
					{(['tree', 'detail', 'lead'] as const).map((t) => (
						<button key={t} type="button" role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
							className={`whitespace-nowrap rounded-full px-3 py-1 ${tab === t ? INK_PILL : ''}`}>
							{t === 'tree' ? 'Agent tree' : t === 'detail' ? 'Detail' : 'Chief of Staff'}
						</button>
					))}
				</div>
				{onClose && (
					<button type="button" onClick={onClose} aria-label="Close the AI workspace"
						className={`${GLASS} flex h-8 w-8 items-center justify-center rounded-full text-secondary`}>✕</button>
				)}
			</header>
			<div className="min-h-0 flex-1 overflow-y-auto px-4 pb-4">
				{tab === 'tree' ? (
					<>
						<Lead team={team} live={live} lead={lead} verdict={judge.v}
							onOpen={info ? () => setTab('lead') : undefined} />
						<div className={S.stem} aria-hidden />
						<div className={S.team}>
							{team.map((a, i) => (
								<AgentCard key={a.id} a={a} order={i} onOpen={() => {
									setPicked(a.id);
									setTab('detail');
								}} />
							))}
						</div>
					</>
				) : tab === 'detail' ? (
					<Detail team={team} picked={picked} onPick={setPicked} />
				) : (
					<LeadView team={team} info={info} live={live} judge={judge} />
				)}
			</div>
		</section>
	);
};
