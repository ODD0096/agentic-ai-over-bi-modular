// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { readLines } from '@core/http/stream';
import type {
	ChartsEvent,
	ChatStreamEvent,
	ErrorEvent,
	ResultEvent,
	SqlEvent,
	StepEvent,
	TeamEvent,
	ToolStepEvent,
} from '@/types/chat';

export type ChatEventCallbacks = {
	onStep: (event: StepEvent) => void;
	/** The SQL the agent is about to run (or has just rewritten). */
	onSql?: (event: SqlEvent) => void;
	onResult: (event: ResultEvent) => void;
	onCharts?: (event: ChartsEvent) => void;
	onError: (event: ErrorEvent) => void;
	onDone?: () => void;
	/** A Chief of Staff tool step started or changed (ADR-21). */
	onToolStep?: (event: ToolStepEvent) => void;
	/** The Chief of Staff's team: its plan, an agent's state, a sub-task, or a team agent's tool step. */
	onTeam?: (event: TeamEvent) => void;
};

export type StreamChatCallbacks = ChatEventCallbacks & {
	/**
	 * Fires once the backend has accepted the request (HTTP 200 + body ready to stream). Useful for committing optimistic state,
	 * e.g. the user message, only after the server agreed to process it, so failures before the stream starts (e.g. 409
	 * "Conversation in progress") don't leave orphan messages in the conversation.
	 */
	onStart?: () => void;
};

/**
 * Reads an already-open SSE `Response` body, dispatching `step`/`sql`/`result`/`charts`/`error` events to `callbacks` as they
 * arrive. Shared by `streamChat` (submitting a new question) and `watchChat` (reattaching to a run already in progress) since
 * both consume the exact same wire format. Each `data:` line is one event; a line is not tied to a blank-line separator.
 *
 * Resolves once `[DONE]` is seen, which is the *only* normal terminator: `result` does not end the read early, because the
 * backend keeps the stream open a little longer to also generate and persist the chart/table bubble (`charts`), and this needs
 * to stay listening to receive it. If the connection closes before `[DONE]` ever arrives (network drop, server restart), the
 * caller has no way to know how the run ended, so this surfaces it via `onError` rather than leaving the UI stuck loading.
 */
export const consumeSseStream = async (
	res: Response,
	callbacks: ChatEventCallbacks,
): Promise<void> => {
	let streamCompleted = false;

	for await (const line of readLines(res)) {
		const trimmed = line.trim();
		if (!trimmed.startsWith('data: ')) continue;

		const data = trimmed.slice(6);
		if (data === '[DONE]') {
			streamCompleted = true;
			break;
		}

		try {
			const event: ChatStreamEvent = JSON.parse(data);
			switch (event.type) {
				case 'step':
					callbacks.onStep(event);
					break;
				case 'sql':
					callbacks.onSql?.(event);
					break;
				case 'result':
					callbacks.onResult(event);
					break;
				case 'charts':
					callbacks.onCharts?.(event);
					break;
				case 'tool_step':
					if (event.agent) callbacks.onTeam?.(event);
					else callbacks.onToolStep?.(event);
					break;
				case 'agent_plan':
				case 'agent':
				case 'subtask':
					callbacks.onTeam?.(event);
					break;
				case 'error':
					streamCompleted = true;
					callbacks.onError(event);
					break;
			}
		} catch {
			// skip malformed lines
		}
		if (streamCompleted) break;
	}

	// Stream closed without [DONE]/result/error: surface it so the UI can drop out of loading instead of hanging forever.
	if (!streamCompleted) {
		callbacks.onError({
			type: 'error',
			message: 'Connection closed before the agent finished.',
		});
		return;
	}

	callbacks.onDone?.();
};
