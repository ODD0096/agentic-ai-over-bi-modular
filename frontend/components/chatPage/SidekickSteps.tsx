// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { type KeyboardEvent, type RefObject, useEffect, useRef, useState } from 'react';
import { Button } from '@/common/Button';
import { ButtonTheme, Size } from '@/enums/button';
import type { SidekickReply } from '@core/services/chat';
import type { SidekickPending, ToolStepEvent } from '@/types/chat';
import C from './sidekickSteps.module.css';

/* The Sidekick's steps (ADR-21 §3), as in Claude Cowork but kept simple: one line per tool call with an icon, a plain
   label, the time and the state; open a line for its detail (the SQL, the sources, the reason for a refusal). A
   waiting run ends in one card: a question with choices, or a draft to keep or discard. */

const PATHS: Record<string, string[]> = {
	database: [
		'M4 6c0 1.7 3.6 3 8 3s8-1.3 8-3-3.6-3-8-3-8 1.3-8 3',
		'M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6',
		'M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6',
	],
	'ruler-measure': ['M3 7h18v10H3z', 'M7 7v3', 'M11 7v4', 'M15 7v3', 'M19 7v4'],
	'trending-up': ['M3 17l6-6 4 4 8-8', 'M14 7h7v7'],
	'git-branch': [
		'M7 18a2 2 0 1 0 0-4 2 2 0 0 0 0 4',
		'M7 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4',
		'M17 10a2 2 0 1 0 0-4 2 2 0 0 0 0 4',
		'M7 6v8',
		'M17 10c0 3-4 3-10 6',
	],
	book: ['M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z', 'M4 19V5'],
	'file-search': [
		'M14 3v4a1 1 0 0 0 1 1h4',
		'M12 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v4',
		'M17.5 17.5m-2.5 0a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0',
		'M19.5 19.5L22 22',
	],
	'file-text': [
		'M14 3v4a1 1 0 0 0 1 1h4',
		'M17 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2z',
		'M9 13h6',
		'M9 17h6',
	],
	'world-search': [
		'M21 12a9 9 0 1 0-9 9',
		'M3.6 9h16.8',
		'M3.6 15H12',
		'M11.5 3a17 17 0 0 0 0 18',
		'M12.5 3a17 17 0 0 1 2.5 8',
		'M18 18m-3 0a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
		'M20.2 20.2L22 22',
	],
	brain: [
		'M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 0V7a3 3 0 0 0-3-3z',
		'M15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 0',
	],
	'shield-check': ['M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z', 'M9 12l2 2 4-4'],
	'message-question': ['M4 5h16v11H9l-5 4z', 'M12 13v.01', 'M12 10a1.5 1.5 0 1 0-1.5-1.5'],
	'file-plus': [
		'M14 3v4a1 1 0 0 0 1 1h4',
		'M17 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2z',
		'M12 11v6',
		'M9 14h6',
	],
	'square-check': ['M4 4h16v16H4z', 'M9 12l2 2 4-4'],
	'folder-plus': ['M4 4h5l2 3h9v12H4z', 'M12 10v6', 'M9 13h6'],
	'layout-dashboard': ['M4 4h6v8H4z', 'M4 16h6v4H4z', 'M14 12h6v8h-6z', 'M14 4h6v4h-6z'],
	users: [
		'M9 7m-4 0a4 4 0 1 0 8 0 4 4 0 1 0-8 0',
		'M3 21v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2',
		'M16 3.13a4 4 0 0 1 0 7.75',
		'M21 21v-2a4 4 0 0 0-3-3.85',
	],
	tool: ['M7 10h3V7L6.5 3.5a6 6 0 0 1 8 8l6 6a2 2 0 0 1-3 3l-6-6a6 6 0 0 1-8-8z'],
	refresh: [
		'M20 11a8 8 0 0 0-14.9-4L4 9',
		'M4 4v5h5',
		'M4 13a8 8 0 0 0 14.9 4l1.1-2',
		'M20 20v-5h-5',
	],
	list: ['M9 6h11', 'M9 12h11', 'M9 18h11', 'M5 6v.01', 'M5 12v.01', 'M5 18v.01'],
	check: ['M5 12l5 5L20 7'],
	spin: ['M20 12a8 8 0 1 1-3-6.2', 'M20 4v5h-5'],
	clock: ['M12 12m-9 0a9 9 0 1 0 18 0 9 9 0 1 0-18 0', 'M12 7v5l3 2'],
	dash: ['M6 12h12'],
	x: ['M6 6l12 12', 'M18 6L6 18'],
	pencil: ['M4 20h4L19 9l-4-4L4 16z', 'M13.5 6.5l4 4'],
	'arrow-right': ['M5 12h14', 'M13 6l6 6-6 6'],
	'arrow-up': ['M12 19V5', 'M6 11l6-6 6 6'],
	'arrow-down': ['M12 5v14', 'M6 13l6 6 6-6'],
};

export const StepIcon = ({ name, className = 'h-4 w-4' }: { name: string; className?: string }) => (
	<svg
		viewBox="0 0 24 24"
		className={className}
		fill="none"
		stroke="currentColor"
		strokeWidth={1.75}
		strokeLinecap="round"
		strokeLinejoin="round"
		aria-hidden
	>
		{(PATHS[name] ?? PATHS.tool).map((d) => (
			<path key={d} d={d} />
		))}
	</svg>
);

// each step's state as an icon (reference, 19 Nov 2026): a green tick, a turning arrow in the accent while it runs, a
// clock while it waits for the person, a dash when it was not allowed, a red cross when it failed
const STATE: Record<ToolStepEvent['status'], { icon: string; label: string; tone: string }> = {
	running: { icon: 'spin', label: 'running', tone: C.running },
	waiting: { icon: 'clock', label: 'waiting for you', tone: C.waiting },
	done: { icon: 'check', label: 'done', tone: C.done },
	refused: { icon: 'dash', label: 'not allowed', tone: C.skipped },
	failed: { icon: 'x', label: 'failed', tone: C.failed },
};

const MAX_ROWS = 5;
const seconds = (ms: number) => (ms >= 100 ? `${(ms / 1000).toFixed(1)}s` : '');

/** One row per step: its state, its plain label and its time; open a row for its detail (the query, the sources,
    the reason for a refusal). */
export const SidekickStepList = ({ steps }: { steps: ToolStepEvent[] }) => {
	const [open, setOpen] = useState<string | null>(null);
	// at most five rows (owner, 20 Nov 2026): the earlier steps fold into one "…" row on top until it is opened
	const [all, setAll] = useState(false);
	const folded = !all && steps.length > MAX_ROWS ? steps.length - (MAX_ROWS - 1) : 0;
	return (
		<ul className={C.rows} aria-label="Steps">
			{folded > 0 && (
				<li>
					<button
						type="button"
						className={C.step}
						onClick={() => setAll(true)}
						aria-label={`Show ${folded} earlier steps`}
					>
						<span className="text-secondary">
							<StepIcon name="check" className="h-[18px] w-[18px]" />
						</span>
						<span className="min-w-0 flex-1 truncate text-secondary">
							… {folded} earlier steps
						</span>
						<span className="shrink-0 text-xs text-secondary">Show</span>
					</button>
				</li>
			)}
			{steps.slice(folded).map((s) => {
				const st = STATE[s.status] ?? STATE.done;
				const isOpen = open === s.id && !!s.detail;
				return (
					<li key={s.id}>
						<button
							type="button"
							className={C.step}
							aria-expanded={isOpen}
							onClick={() => setOpen(isOpen ? null : s.id)}
						>
							<span className={st.tone} title={st.label} aria-label={st.label}>
								<StepIcon name={st.icon} className="h-[18px] w-[18px]" />
							</span>
							<span
								className={`min-w-0 flex-1 truncate ${s.status === 'refused' ? 'text-secondary' : ''}`}
							>
								{s.label}
							</span>
							<span className="shrink-0 text-xs tabular-nums text-secondary">
								{seconds(s.ms) || '—'}
							</span>
						</button>
						{isOpen && (
							<pre className="mx-5 mb-3 ml-[52px] whitespace-pre-wrap rounded-lg bg-black/[0.04] px-3 py-2 font-mono text-xs text-secondary dark:bg-white/5">
								{s.detail}
							</pre>
						)}
					</li>
				);
			})}
		</ul>
	);
};

/** The steps as a card: a title ("Working" while it runs), how many are done, and one row per step. */
export const SidekickStepsCard = ({
	steps,
	title,
	live = false,
}: {
	steps: ToolStepEvent[];
	title: string;
	live?: boolean;
}) => {
	const done = steps.filter((s) => s.status === 'done').length;
	return (
		<div className={C.card} aria-live={live ? 'polite' : undefined}>
			<div className={`${C.head} flex items-center gap-3 px-5 py-3.5`}>
				<span className="text-secondary">
					<StepIcon name="list" className="h-5 w-5" />
				</span>
				<p className="text-base font-semibold">{title}</p>
				<span className={`ms-auto ${C.pill}`}>
					{done} of {steps.length} done
				</span>
			</div>
			<SidekickStepList steps={steps} />
		</div>
	);
};

/** The finished answer's steps, collapsed to one line ("5 steps · 3.2 s") until opened. */
export const SidekickStepsSummary = ({ steps }: { steps: ToolStepEvent[] }) => {
	const [open, setOpen] = useState(false);
	if (steps.length === 0) return null;
	const total = steps.reduce((n, s) => n + (s.ms || 0), 0);
	return (
		<div className="mb-2 rounded-lg border border-[var(--ff-border-subtle)] px-3 py-1.5">
			<button
				type="button"
				className="flex w-full items-center gap-2 text-xs text-secondary"
				aria-expanded={open}
				onClick={() => setOpen(!open)}
			>
				<span className="flex -space-x-1">
					{steps.slice(0, 5).map((s) => (
						<StepIcon key={s.id} name={s.icon} className="h-3.5 w-3.5" />
					))}
				</span>
				<span>
					{steps.length} {steps.length === 1 ? 'step' : 'steps'}
					{total ? ` · ${(total / 1000).toFixed(1)} s` : ''}
				</span>
				<span className="flex-1" />
				<span className={`ff-nav-chevron ${open ? 'ff-nav-chevron-open' : ''}`} aria-hidden>
					›
				</span>
			</button>
			{open && (
				<div className="mt-2">
					<SidekickStepsCard steps={steps} title="Steps" />
				</div>
			)}
		</div>
	);
};

type Reply = SidekickReply;

/** What a waiting run asks: a question with choices (and a free answer), or a draft to keep or discard. */
export const SidekickPendingCard = ({
	pending,
	onReply,
}: {
	pending: SidekickPending;
	onReply: (reply: Reply, said: string) => void;
}) => {
	const [sent, setSent] = useState(false);
	// the card is what the person must act on: bring it into view above the suggestions and the input
	const card = useRef<HTMLDivElement>(null);
	useEffect(() => {
		const t = setTimeout(
			() => card.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }),
			300,
		);
		return () => clearTimeout(t);
	}, []);
	const send = (reply: Reply, said: string) => {
		if (sent) return;
		setSent(true);
		onReply(reply, said);
	};
	if (pending.kind === 'retry') {
		return (
			<div
				ref={card}
				className="mt-2 flex flex-wrap items-center gap-3 rounded-xl border border-[var(--ff-border)] px-3 py-2.5"
			>
				<StepIcon name="refresh" className="h-5 w-5" />
				<p className="min-w-0 flex-1 text-xs text-secondary">
					The steps already done are kept; nothing runs twice.
				</p>
				<Button
					type="button"
					theme={ButtonTheme.Primary}
					size={Size.SMALL}
					disabled={sent}
					onClick={() => send({ retry: true }, 'Try again')}
				>
					Try again
				</Button>
			</div>
		);
	}
	if (pending.kind === 'approval') {
		return (
			<div
				ref={card}
				className="mt-2 flex flex-wrap items-center gap-3 rounded-xl border border-[var(--ff-warn-border)] px-3 py-2.5"
			>
				<StepIcon
					name={
						pending.proposal_kind === 'dashboard'
							? 'layout-dashboard'
							: pending.proposal_kind === 'task'
								? 'square-check'
								: pending.proposal_kind === 'memory'
									? 'brain'
									: 'file-plus'
					}
					className="h-5 w-5"
				/>
				<div className="min-w-0 flex-1">
					<p className="text-sm font-medium">{pending.summary}</p>
					<p className="text-xs text-secondary">
						A draft: nothing is made until you keep it.
					</p>
				</div>
				<Button
					type="button"
					theme={ButtonTheme.Primary}
					size={Size.SMALL}
					disabled={sent}
					onClick={() => send({ proposal_id: pending.proposal_id, keep: true }, 'Keep')}
				>
					Keep
				</Button>
				<Button
					type="button"
					theme={ButtonTheme.Outline}
					size={Size.SMALL}
					disabled={sent}
					onClick={() =>
						send({ proposal_id: pending.proposal_id, keep: false }, 'Discard')
					}
				>
					Discard
				</Button>
			</div>
		);
	}
	return <QuestionCard pending={pending} sent={sent} send={send} cardRef={card} />;
};

/** Skip takes the first choice, said so, so the run goes on with a reading the person can see (and the data check
    still sees what the question is about); without choices it asks the lead to state its assumption. */
const skipReply = (choices: string[]): { reply: Reply; said: string } =>
	choices.length > 0
		? {
				reply: {
					answer: `Skipped: take the first option (${choices[0]}) and say in the answer that you assumed it.`,
				},
				said: `Skipped · ${choices[0]}`,
			}
		: {
				reply: {
					answer: 'Skipped: go on with the most likely reading and say in the answer what you assumed.',
				},
				said: 'Skipped',
			};

/** The interview question (reference, 19 Nov 2026): numbered choices, "Something else…", ↑ ↓ to move, Enter to choose,
    a number to choose directly, Esc or Skip to go on with option 1. */
const QuestionCard = ({
	pending,
	sent,
	send,
	cardRef,
}: {
	pending: Extract<SidekickPending, { kind: 'question' }>;
	sent: boolean;
	send: (reply: Reply, said: string) => void;
	cardRef: RefObject<HTMLDivElement | null>;
}) => {
	const choices = pending.choices;
	const other = choices.length; // the "Something else…" row
	const [active, setActive] = useState(0);
	const [text, setText] = useState('');
	const input = useRef<HTMLInputElement>(null);
	useEffect(() => {
		cardRef.current?.focus({ preventScroll: true });
	}, [cardRef]);
	// H4: the answer names its question (a closed question is refused, the same answer twice is not run twice) and
	// the card takes the question's shape: one choice, several (ticked, then Send), or only a typed answer
	const qid = pending.question_id ? { question_id: pending.question_id } : {};
	const multi = pending.answer_type === 'multi';
	const [picked, setPicked] = useState<string[]>([]);
	const skip = () => {
		const s = skipReply(choices);
		send({ ...s.reply, ...qid } as Reply, s.said);
	};
	const sendPicked = () => {
		if (picked.length) send({ answer: picked.join('; '), ...qid }, picked.join(' · '));
	};
	const choose = (i: number) => {
		if (i >= choices.length) input.current?.focus();
		else if (multi)
			setPicked((p) =>
				p.includes(choices[i]) ? p.filter((c) => c !== choices[i]) : [...p, choices[i]],
			);
		else send({ answer: choices[i], ...qid }, choices[i]);
	};
	const onKey = (e: KeyboardEvent) => {
		if (sent) return;
		const typing = e.target === input.current;
		if (e.key === 'Escape') {
			e.preventDefault();
			if (typing) cardRef.current?.focus();
			else skip();
		} else if (e.key === 'ArrowDown') {
			e.preventDefault();
			setActive((a) => Math.min(other, a + 1));
			if (active + 1 >= other) input.current?.focus();
		} else if (e.key === 'ArrowUp') {
			e.preventDefault();
			setActive((a) => Math.max(0, a - 1));
			if (typing) cardRef.current?.focus();
		} else if (!typing && e.key === 'Enter') {
			e.preventDefault();
			choose(active);
		} else if (!typing && /^[1-9]$/.test(e.key) && Number(e.key) <= choices.length) {
			e.preventDefault();
			choose(Number(e.key) - 1);
		}
	};
	return (
		<div
			ref={cardRef}
			tabIndex={-1}
			onKeyDown={onKey}
			role="group"
			aria-label={pending.question}
			className={`${C.card} ${C.question} mt-2 outline-none ${sent ? 'pointer-events-none opacity-60' : ''}`}
		>
			<div className={`${C.head} flex items-center gap-3 px-5 py-4`}>
				<p className="min-w-0 flex-1 text-base font-medium leading-snug">
					{pending.question}
				</p>
				<button
					type="button"
					onClick={skip}
					aria-label="Skip this question"
					title="Skip: go on with option 1"
					className="rounded-full p-1.5 text-secondary hover:bg-black/5 dark:hover:bg-white/10"
				>
					<StepIcon name="x" className="h-4 w-4" />
				</button>
			</div>
			<div
				className={C.rows}
				role="listbox"
				aria-label="Choices"
				aria-multiselectable={multi || undefined}
			>
				{choices.map((c, i) => (
					<button
						key={c}
						type="button"
						role="option"
						aria-selected={multi ? picked.includes(c) : active === i}
						disabled={sent}
						className={`${C.choice} ${active === i ? C.active : ''}`}
						onMouseEnter={() => setActive(i)}
						onClick={() => choose(i)}
					>
						<span className={C.key}>
							{multi && picked.includes(c) ? (
								<StepIcon name="check" className="h-4 w-4" />
							) : (
								i + 1
							)}
						</span>
						<span className="min-w-0 flex-1 text-[15px]">{c}</span>
						{!multi && (
							<span className={C.arrow}>
								<StepIcon name="arrow-right" className="h-4 w-4" />
							</span>
						)}
					</button>
				))}
				<form
					className={`${C.choice} ${active === other ? C.active : ''}`}
					onMouseEnter={() => setActive(other)}
					onSubmit={(e) => {
						e.preventDefault();
						if (text.trim()) send({ answer: text.trim(), ...qid }, text.trim());
					}}
				>
					<span className={C.key}>
						<StepIcon name="pencil" className="h-4 w-4" />
					</span>
					<input
						ref={input}
						value={text}
						disabled={sent}
						placeholder={choices.length ? 'Something else…' : 'Type your answer…'}
						aria-label={choices.length ? 'Something else' : 'Your answer'}
						onFocus={() => setActive(other)}
						onChange={(e) => setText(e.target.value)}
						className="min-w-0 flex-1 bg-transparent text-[15px] outline-none placeholder:text-[var(--ff-fg-muted)]"
					/>
					{text.trim() && (
						<button type="submit" className={C.arrow} aria-label="Send">
							<StepIcon name="arrow-right" className="h-4 w-4" />
						</button>
					)}
				</form>
			</div>
			<div
				className={`flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3 text-sm text-secondary ${C.rows}`}
				style={{ borderTop: '1px solid rgba(127,127,127,0.12)' }}
			>
				<span className="hidden items-center gap-1.5 sm:inline-flex">
					<span className={C.kbd}>
						<StepIcon name="arrow-up" className="h-3.5 w-3.5" />
					</span>
					<span className={C.kbd}>
						<StepIcon name="arrow-down" className="h-3.5 w-3.5" />
					</span>{' '}
					navigate
				</span>
				<span className="hidden items-center gap-1.5 sm:inline-flex">
					<span className={C.kbd}>Enter</span> select
				</span>
				<span className="hidden items-center gap-1.5 sm:inline-flex">
					<span className={C.kbd}>Esc</span> skip
				</span>
				{multi && (
					<button
						type="button"
						onClick={sendPicked}
						disabled={sent || picked.length === 0}
						className="ms-auto rounded-full bg-[var(--ff-fg)] px-4 py-1.5 text-sm text-[var(--ff-bg)] transition active:scale-[0.97] disabled:opacity-40"
					>
						Send{picked.length ? ` (${picked.length})` : ''}
					</button>
				)}
				<button
					type="button"
					onClick={skip}
					disabled={sent}
					title={choices.length ? `Goes on with option 1: ${choices[0]}` : undefined}
					className={`${multi ? '' : 'ms-auto '}rounded-full border border-black/15 px-4 py-1.5 text-sm text-[var(--ff-fg)] transition active:scale-[0.97] dark:border-white/15`}
				>
					Skip
				</button>
			</div>
		</div>
	);
};
