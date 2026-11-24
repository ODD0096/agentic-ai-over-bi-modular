// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ChatHome } from './ChatHome';
import type { ChatMessage, GraphStep } from '@/types/chat';
import { SkeletonBlock } from '@/common/Skeleton';
import { MessageBubble } from './MessageBubble';
import { ThinkingMessage } from './ThinkingMessage';
import type { SidekickReply } from '@core/services/chat';
import { GLASS, INK_PILL } from './glass';
import { SidekickPendingCard, SidekickStepsSummary } from './SidekickSteps';
import { ExecutiveAnswer, splitExecutive } from './ExecutiveAnswer';
import { compose } from '@lib/chat/compose';

type MessageListProps = {
	messages: ChatMessage[];
	isLoading: boolean;
	steps: GraphStep[];
	/** SQL the running agent has produced but not finished executing. */
	liveSql?: string | null;
	messageListLoading?: boolean;
	/** Ask a question picked on the empty chat. */
	onPick?: (question: string) => void;
	/** Answer a waiting Sidekick run: its question, or Keep / Discard of its draft (ADR-21). */
	onSidekickReply?: (threadId: string, reply: SidekickReply, said: string) => void;
	/** What follows the last answer in the same scroll (the follow-up questions), never over it. */
	footer?: ReactNode;
	/** The answer whose agent tree the AI workspace shows, and the toggle under each answer that used a team. */
	shownTeamMsgId?: string | null;
	onToggleTeam?: (messageId: string) => void;
};

/** The executive answer (summary card, final chart, full explanation) is for an answer the agent team worked on
    (product owner, 19 Nov 2026); a simple answer reads as an ordinary message. */

const executive = (m: ChatMessage) => !!m.sidekick?.team?.length && !!splitExecutive(m.content);

/** A simple answer written with the executive headings: the same text without them. */
function plain(m: ChatMessage): ChatMessage {
	if (!m.sidekick || executive(m)) return m;
	const ex = splitExecutive(m.content);
	return ex ? { ...m, content: [ex.summary, ex.full].filter(Boolean).join('\n\n') } : m;
}

/** The assistant parts of the same answer that come before message i (the text before its chart). */
function turnBefore(messages: ChatMessage[], i: number): ChatMessage[] {
	const out: ChatMessage[] = [];
	for (let j = i - 1; j >= 0 && messages[j].role === 'assistant'; j--) out.unshift(messages[j]);
	return out;
}

export const MessageList = ({
	messages,
	isLoading,
	steps,
	liveSql,
	messageListLoading = false,
	onPick,
	onSidekickReply,
	footer,
	shownTeamMsgId = null,
	onToggleTeam,
}: MessageListProps) => {
	const bottomRef = useRef<HTMLDivElement>(null);
	const empty = messages.length === 0 && !isLoading;
	// Keep the empty home on screen for a moment after the first question, so it can fade out.
	const [leaving, setLeaving] = useState(false);
	const wasEmpty = useRef(empty);
	useEffect(() => {
		if (wasEmpty.current && !empty) {
			setLeaving(true);
			const t = setTimeout(() => setLeaving(false), 450);
			wasEmpty.current = false;
			return () => clearTimeout(t);
		}
		wasEmpty.current = empty;
	}, [empty]);

	// Re-pin to the bottom whenever the rendered content grows. `steps` is
	// tracked by identity rather than length because a step event that only
	// attaches a node's thought keeps the list the same length while making it
	// taller, and `liveSql` because the SQL block lands between step events —
	// neither would scroll into view otherwise.
	useEffect(() => {
		bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
	}, [messages.length, isLoading, steps, liveSql]);

	const waitingCard = (msg: ChatMessage, i: number) =>
		!!msg.sidekick?.pending && i === messages.length - 1 && !isLoading && !!onSidekickReply;

	if (messageListLoading) {
		return (
			<div
				className="flex flex-1 flex-col gap-4 p-6"
				role="status"
				aria-label="Loading messages"
			>
				<SkeletonBlock className="h-16 w-2/3" />
				<SkeletonBlock className="ml-auto h-12 w-1/2" />
				<SkeletonBlock className="h-20 w-3/5" />
			</div>
		);
	}

	// eslint-disable-next-line react-hooks/refs -- the first render after the first question still shows the home, fading
	if (empty || leaving || (wasEmpty.current && !empty)) {
		return (
			<div className="relative flex min-h-0 flex-1 flex-col overflow-y-auto">
				<ChatHome onPick={(q) => onPick?.(q)} leaving={!empty} />
			</div>
		);
	}

	return (
		<div className="min-h-0 flex-1 overflow-y-auto">
			<div className="mx-auto max-w-3xl space-y-5 px-4 py-8">
				{messages.map((msg, i) => (
					<div key={msg.id}>
						{msg.sidekick && (
							<div className="flex flex-wrap items-center gap-2">
								{/* the steps take the row; the figure label and the tree button wrap under them in a narrow column */}
								<div className="min-w-[16rem] flex-1 basis-[16rem]">
									<SidekickStepsSummary steps={msg.sidekick.steps} />
								</div>
								{/* the figure check stays in the run's record and the judge; it is not shown to the person (owner, 20 Nov 2026) */}
								{!!msg.sidekick.team?.length && onToggleTeam && (
									<button
										type="button"
										onClick={() => onToggleTeam(msg.id)}
										aria-pressed={shownTeamMsgId === msg.id}
										className={`${GLASS} ms-auto shrink-0 rounded-full px-3 py-1 text-xs font-medium transition active:scale-[0.97] ${shownTeamMsgId === msg.id ? INK_PILL : ''}`}
									>
										{shownTeamMsgId === msg.id
											? 'Hide agent tree'
											: `Agent tree · ${msg.sidekick.team.length} agents`}
									</button>
								)}
							</div>
						)}
						{/* a card that waits on the person carries its own question or draft: the bubble would say it twice */}
						{executive(msg) &&
							!waitingCard(msg, i) &&
							(() => {
								const ex = splitExecutive(msg.content)!;
								return (
									<ExecutiveAnswer
										summary={ex.summary}
										full={ex.full}
										actions={
											<MessageBubble
												message={{ ...msg, content: '' }}
												question={
													[...messages.slice(0, i)]
														.reverse()
														.find((m) => m.role === 'user')?.content
												}
												onAsk={compose}
												actions={
													!isLoading &&
													messages[i + 1]?.role !== 'assistant'
												}
											/>
										}
									/>
								);
							})()}
						{!waitingCard(msg, i) && !executive(msg) && (
							<MessageBubble
								message={plain(msg)}
								question={
									[...messages.slice(0, i)]
										.reverse()
										.find((m) => m.role === 'user')?.content
								}
								// a click on a data point puts its question in the chat box; the reader sends it
								onAsk={compose}
								continued={
									i > 0 &&
									messages[i - 1].role === 'assistant' &&
									msg.role === 'assistant'
								}
								// one row of actions per answer: under its last part (the chart follows the text), for the whole answer
								actions={
									msg.role === 'assistant' &&
									messages[i + 1]?.role !== 'assistant' &&
									!(isLoading && i === messages.length - 1)
								}
								earlier={turnBefore(messages, i)}
								// how long the answer took: from the question to this (last) part of the answer
								seconds={(() => {
									const q = [...messages.slice(0, i)]
										.reverse()
										.find((m) => m.role === 'user');
									return msg.role === 'assistant' && q
										? Math.max(
												0,
												Math.round((msg.timestamp - q.timestamp) / 1000),
											)
										: undefined;
								})()}
							/>
						)}
						{waitingCard(msg, i) && msg.sidekick?.pending && onSidekickReply && (
							<SidekickPendingCard
								pending={msg.sidekick.pending}
								onReply={(reply, said) =>
									onSidekickReply(msg.sidekick!.thread_id, reply, said)
								}
							/>
						)}
					</div>
				))}
				{isLoading && (
					<ThinkingMessage
						steps={steps}
						liveSql={liveSql}
						awaitingChart={messages[messages.length - 1]?.role === 'assistant'}
					/>
				)}
				{footer}
				<div ref={bottomRef} />
			</div>
		</div>
	);
};
