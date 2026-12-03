// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useReveal } from '@lib/chat/useReveal';
import { useMemo } from 'react';
import type { ChatMessage } from '@/types/chat';
import { CopyButton } from '@/common/Button';
import { formatDate } from '@/common/date';
import { parseSqlResponse, type ParsedTable } from '@lib/parseSqlResponse';
import { SqlBlock } from '@/common/SqlBlock';
import { DynamicTable } from './DynamicTable';
import { columnLabel, formatValue } from '@lib/chat/formatValue';
import { FormattedContent } from './FormattedContent';
import { OpenUIAnswer, chartRows, chartTitle } from './OpenUIAnswer';
import { DotBadge } from '@components/personal/DotBadge';
import { AnswerActions } from '@components/chatPage/AnswerActions';
import { ReadAloud } from '@components/voice/ReadAloud';
import { MakeTaskButton } from '@components/tasks/MakeTaskButton';
import { figureTitle, splitCheck } from '@lib/chat/answerCheck';
import type { AnswerCheck } from '@/types/chat';

type SingleCellResult = { column: string; value: string };

type QueryResultsSectionProps = {
	sqlResponse: string | undefined;
	parsedTable: ParsedTable | null;
	singleCell: SingleCellResult | null;
	className?: string;
};

const QueryResultsSection = ({
	sqlResponse,
	parsedTable,
	singleCell,
	className,
}: QueryResultsSectionProps) => (
	<div className={className} data-no-translate>
		{!sqlResponse && <p className="text-xs italic text-secondary">No rows returned.</p>}
		{sqlResponse && singleCell && (
			<div className="ff-single">
				<span>{columnLabel(singleCell.column)}</span>
				<b title={singleCell.value}>{formatValue(singleCell.column, singleCell.value)}</b>
			</div>
		)}
		{/* one row of several figures reads as key figures, as ChatGPT shows them, not as a wide table */}
		{sqlResponse &&
		parsedTable &&
		!singleCell &&
		parsedTable.rows.length === 1 &&
		parsedTable.columns.length <= 10 ? (
			<div className="ff-stats">
				{parsedTable.columns.map((c) => (
					<div key={c} className="ff-stat">
						<span>{columnLabel(c)}</span>
						<b title={String(parsedTable.rows[0][c] ?? '')}>
							{formatValue(c, parsedTable.rows[0][c])}
						</b>
					</div>
				))}
			</div>
		) : (
			sqlResponse && parsedTable && !singleCell && <DynamicTable table={parsedTable} />
		)}
		{sqlResponse && !parsedTable && (
			<details className="ff-sql">
				<summary>Show raw result</summary>
				<div className="group relative mt-2 overflow-hidden rounded-lg bg-zinc-900">
					<div className="flex items-center justify-between border-b border-zinc-700 px-3 py-1.5">
						{/* Dark in both themes, so the light-theme text tokens do not apply here. */}
						<span className="text-xs font-medium text-zinc-400">Raw</span>
						<CopyButton text={sqlResponse} />
					</div>
					<pre className="overflow-x-auto p-3 text-xs leading-relaxed text-zinc-100">
						<code>{sqlResponse}</code>
					</pre>
				</div>
			</details>
		)}
	</div>
);

type MessageBubbleProps = {
	message: ChatMessage;
	/** The question this answer belongs to, for composing its OpenUI page. */
	question?: string;
	/** Ask a follow-up (a click on a chart item in the OpenUI page). */
	onAsk?: (q: string) => void;
	/** The second part of the same answer (its chart or table): drawn without the agent's name again, as ChatGPT does. */
	continued?: boolean;
	/** show the action row here (it sits once, under the last part of an answer) */
	actions?: boolean;
	/** the earlier parts of the same answer, so the one action row covers them too */
	earlier?: ChatMessage[];
	/** seconds from the question to this answer */
	seconds?: number;
};

/** Which figures of the answer were checked against the data (spec 1.3): "Checked against the data" when all of them,
    "Partly checked" with the checked ones; a hover on a figure names its metric, version, source table and period. */
const CheckLabel = ({ check }: { check: AnswerCheck }) => (
	<span
		className="ff-ai-tag"
		data-check={check.state}
		aria-label={
			check.state === 'checked'
				? 'Checked against the data'
				: 'Partly checked against the data'
		}
	>
		<i aria-hidden>✓</i>
		{check.state === 'checked' ? 'Checked against the data' : 'Partly checked'}
		{': '}
		{check.figures.map((f, i) => (
			<abbr key={`${f.text}-${i}`} title={figureTitle(f)} className="no-underline">
				{i > 0 ? ', ' : ''}
				{f.text}
			</abbr>
		))}
		{check.state === 'partly' && check.unchecked.length > 0 && (
			<> · not checked: {check.unchecked.join(', ')}</>
		)}
	</span>
);

/** True when the assistant message embeds a ResultChart fence (illumex Message 2). */
const hasEmbeddedChart = (content: string): boolean =>
	/(^|\n)```(?:chart|chart-carousel)\b/.test(content);

/** "Answered by the Chief of Staff with the Forecasting Agent and …" from the team that worked on the answer. */
const answeredBy = (
	team?: { name: string; status: string }[],
	mode?: { mode: string; reason: string; task_type?: string } | null,
): string => {
	// H3: an answer written without a model says so, and where it read the figure (mode.py)
	if (mode?.mode === 'DIRECT')
		return mode.task_type === 'plan_read'
			? 'Answered directly from the plan engine · no agent'
			: mode.task_type === 'variance_read'
				? 'Answered directly from the variance result · no agent'
				: 'Answered directly from the Company Brain · no agent';
	if (mode?.mode === 'WORKFLOW')
		return mode.task_type === 'process_decision'
			? 'Read your decisions in Work · no agent'
			: 'Pointed to the Workspace · no agent';
	if (mode?.mode === 'AI_FUNCTION')
		return 'Drafted by the Variance & Commentary Agent · one call, no tools';
	const names = (team ?? []).filter((a) => a.status !== 'failed').map((a) => a.name);
	if (names.length === 0) return 'Answered by the Chief of Staff';
	const list =
		names.length === 1
			? names[0]
			: `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
	return `Answered by the Chief of Staff with the ${list}`;
};

export const MessageBubble = ({
	message,
	question = '',
	onAsk,
	continued = false,
	actions = true,
	earlier = [],
	seconds,
}: MessageBubbleProps) => {
	const isUser = message.role === 'user';
	// the label block travels in the stored answer; it is shown as a label, never as text
	const { text: body, check } = useMemo(
		() => (isUser ? { text: message.content, check: null } : splitCheck(message.content)),
		[isUser, message.content],
	);
	const parsedTable = useMemo(() => parseSqlResponse(message.sqlResponse), [message.sqlResponse]);

	const singleCellResult = useMemo<SingleCellResult | null>(() => {
		if (!parsedTable) return null;
		if (parsedTable.rows.length !== 1 || parsedTable.columns.length !== 1) return null;
		const [column] = parsedTable.columns;
		return { column, value: parsedTable.rows[0][column] ?? '' };
	}, [parsedTable]);

	// Illumex layout:
	// Message 1 — text + SQL (no table)
	// Message 2 — charts only, OR table only
	const showCharts = !isUser && hasEmbeddedChart(message.content);
	const showSql = !isUser && Boolean(message.sql) && !showCharts;
	const showQueryResults = !isUser && !showCharts && Boolean(message.sqlResponse);
	const showText = Boolean(body.trim());
	const openUiRows = useMemo(
		() => (showCharts ? chartRows(message.content) : null),
		[showCharts, message.content],
	);

	// Stretch assistant bubbles that carry SQL / charts / tables to the same
	// width so Message 2 matches Message 1's SQL block.
	const wideAssistant = !isUser && (showSql || showCharts || showQueryResults);

	const reveal = useReveal(body, !isUser && !!message.live && !showCharts);

	// the whole answer (text and chart) for the one action row
	const whole = useMemo<ChatMessage>(
		() =>
			earlier.length
				? {
						...message,
						content: [...earlier.map((m) => splitCheck(m.content).text), body].join(
							'\n\n',
						),
						sql: earlier.find((m) => m.sql)?.sql ?? message.sql,
					}
				: { ...message, content: body },
		[earlier, message, body],
	);
	const wholeSql = earlier.length ? whole.sql : showSql ? message.sql : undefined;
	const wholeSqlLabel = wholeSql?.trim().toUpperCase().startsWith('PREDICT') ? 'PQL' : 'SQL';

	if (isUser) {
		return (
			<div className="flex justify-end">
				<div className="ff-user-bubble max-w-[80%] rounded-3xl px-5 py-2.5">
					<FormattedContent
						content={message.content}
						className="text-[15px] leading-relaxed"
					/>
				</div>
			</div>
		);
	}

	// an answer that reads the published forecasts is labelled, quietly, as AI-made
	const usesForecast = /approved_forecast/i.test(`${wholeSql ?? ''} ${message.sql ?? ''}`);

	return (
		<div className="flex justify-start">
			<div className={`ff-agent-card ${wideAssistant ? 'w-full' : 'max-w-full'}`}>
				{!continued && (
					<div className="ff-agent-head">
						<DotBadge role="chat" size={24} />
						{/* who answered (audit 20 Nov 2026): the Chief of Staff and the specialists it called for this answer */}
						<span className="min-w-0 truncate text-xs text-[var(--ff-fg-muted)]">
							{message.sidekick
								? answeredBy(message.sidekick.team, message.sidekick.mode)
								: 'Answered by the analyst'}
						</span>
						<time>{formatDate(message.timestamp, 'HH:mm')}</time>
					</div>
				)}

				{showText &&
					(showCharts && openUiRows ? (
						<OpenUIAnswer
							messageId={message.id}
							question={question}
							rows={openUiRows}
							onAsk={onAsk}
							title={chartTitle(message.content)}
							fallback={
								<FormattedContent
									content={body}
									className="ff-answer text-[15px] leading-relaxed"
								/>
							}
						/>
					) : (
						<FormattedContent
							content={reveal.shown}
							className="ff-answer text-[15px] leading-relaxed"
						/>
					))}

				{showQueryResults && reveal.done && (
					<QueryResultsSection
						sqlResponse={message.sqlResponse}
						parsedTable={parsedTable}
						singleCell={singleCellResult}
						className={showText ? 'mt-3' : undefined}
					/>
				)}

				{showText && reveal.done && check && <CheckLabel check={check} />}

				{showText && reveal.done && usesForecast && (
					<span
						className="ff-ai-tag"
						title="Part of this answer comes from a forecast made by an approved AI model, not from recorded data."
					>
						<i aria-hidden>✦</i> AI forecast · approved model
					</span>
				)}

				{showText && reveal.done && actions && (
					<AnswerActions
						message={whole}
						question={question}
						seconds={seconds}
						readAloud={<ReadAloud text={whole.content} />}
						makeTask={<MakeTaskButton question={question} answerText={whole.content} />}
						sqlLabel={wholeSqlLabel}
						sql={
							wholeSql ? (
								<SqlBlock sql={wholeSql} label={wholeSqlLabel} className="mt-2" />
							) : undefined
						}
					/>
				)}
			</div>
		</div>
	);
};
