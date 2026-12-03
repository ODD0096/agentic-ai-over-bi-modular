// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import { isApiError } from '@core/http/errors';
import type { ChatRequest } from '@/types/chat';
import { pickParam } from '@lib/chat/modelPick';
import { toolsParam } from '@lib/chat/toolPick';
import { consumeSseStream, type ChatEventCallbacks, type StreamChatCallbacks } from './chat.stream';

/** The person's reply to a waiting Chief of Staff run: an answer to its question, Keep / Discard of its draft, or Try again on one the model left unfinished. */
export type SidekickReply =
	| { answer: string; question_id?: string }
	| { proposal_id: string; keep: boolean }
	| { retry: true };

/**
 * Chat runs stream their answer, so these functions return an `AbortController` at once and report through callbacks; they
 * never reject. A request the caller cancels is silent.
 */
export const createChatService = (http: HttpClient) => {
	/** Open a stream and feed it to the callbacks; any failure ends in `onError` (or `onDone`, when `quietHttpFailure`). */
	const run = (
		controller: AbortController,
		open: () => Promise<Response>,
		callbacks: StreamChatCallbacks,
		{ quietHttpFailure = false }: { quietHttpFailure?: boolean } = {},
	) => {
		void (async () => {
			try {
				const res = await open();
				callbacks.onStart?.();
				await consumeSseStream(res, callbacks);
			} catch (failure) {
				if (
					controller.signal.aborted ||
					(isApiError(failure) && failure.code === 'aborted')
				)
					return;
				// an answer with an error status: a run watched for nothing in progress just ends, anything else says why
				if (quietHttpFailure && isApiError(failure) && failure.status > 0) {
					callbacks.onDone?.();
					return;
				}
				callbacks.onError({
					type: 'error',
					message: failure instanceof Error ? failure.message : 'Unknown error',
				});
			}
		})();
		return controller;
	};

	return {
		/** Opens an SSE connection to `POST /api/chat/completions` and invokes callbacks as events arrive. Returns an AbortController to cancel mid-stream. */
		streamChat: (payload: ChatRequest, callbacks: StreamChatCallbacks): AbortController => {
			const controller = new AbortController();
			return run(
				controller,
				// The backend answers with the SQL/prose first (`result`), then generates and persists the chart/table bubble itself
				// and streams it back as a separate `charts` event, so no second request is needed from here.
				() =>
					http.stream(endpoints.chat.completions(), {
						method: 'POST',
						headers: { 'x-auto-ontology-source': 'app' },
						body: {
							question: payload.question,
							conversation_id: payload.conversationId ?? undefined,
							target_db: payload.target_db ?? undefined,
							evidence: payload.evidence ?? undefined,
							// the model and reasoning chosen in the chat box (none: the default)
							model: pickParam(),
							// the tools chosen in the chat box ([] = Auto; enforced by the API, ADR-20)
							tools: toolsParam(),
						},
						signal: controller.signal,
					}),
				callbacks,
			);
		},

		/**
		 * Reattaches to a run already in progress for `conversationId`, if any (after a page reload, or reopening the browser
		 * mid-response). Replays every step buffered server-side since the run started, then keeps tailing live updates the
		 * same way `streamChat` does. If nothing is running, the connection closes immediately with `[DONE]` and `onDone` fires
		 * with no step/result/error events: a silent no-op, not an error.
		 */
		watchChat: (conversationId: string, callbacks: ChatEventCallbacks): AbortController => {
			const controller = new AbortController();
			return run(
				controller,
				() =>
					http.stream(endpoints.chat.watch(), {
						query: { conversation_id: conversationId },
						signal: controller.signal,
					}),
				callbacks,
				{ quietHttpFailure: true },
			);
		},

		/**
		 * Aborts the run in flight for `conversationId`, freeing the conversation so the next question isn't rejected with 409.
		 * Best-effort: aborting the browser's own stream is what the person sees, and a failed cancel only means the agent
		 * finishes on its own.
		 */
		cancelChat: async (conversationId: string): Promise<void> => {
			try {
				await http.post(endpoints.chat.cancel(), undefined, {
					query: { conversation_id: conversationId },
				});
			} catch {
				// best effort
			}
		},

		/** The person's reply to a waiting Sidekick run. The rest of the run streams back exactly like a chat answer. */
		answerSidekick: (
			threadId: string,
			reply: SidekickReply,
			conversationId: string | null | undefined,
			callbacks: StreamChatCallbacks,
		): AbortController => {
			const controller = new AbortController();
			return run(
				controller,
				() =>
					http.stream(endpoints.chat.sidekickAnswer(threadId), {
						method: 'POST',
						body: { ...reply, conversation_id: conversationId ?? undefined },
						signal: controller.signal,
					}),
				callbacks,
			);
		},
	};
};

export type ChatService = ReturnType<typeof createChatService>;

export const chatService = createChatService(appHttp);
