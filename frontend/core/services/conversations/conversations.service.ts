// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { SidekickInfo } from '@/types/chat';
import type { ConversationDetail, ConversationSummary } from './conversations.mappers';

export const createConversationService = (http: HttpClient) => {
	/** The Sidekick info of the conversation's answers, by message id; none when the Sidekick never answered here. */
	const sidekickInfos = async (id: string): Promise<Record<string, SidekickInfo>> => {
		try {
			const body = await http.get<{ messages?: Record<string, SidekickInfo> } | undefined>(
				endpoints.conversations.sidekick(id),
			);
			return body?.messages ?? {};
		} catch {
			return {};
		}
	};

	return {
		list: () => http.get<ConversationSummary[]>(endpoints.conversations.list()),

		create: (title: string) =>
			http.post<ConversationSummary>(endpoints.conversations.list(), { title }),

		/** The conversation with each answer's Sidekick steps joined in. Missing Sidekick info never fails the read. */
		get: async (id: string): Promise<ConversationDetail> => {
			const [detail, infos] = await Promise.all([
				http.get<ConversationDetail>(endpoints.conversations.byId(id)),
				sidekickInfos(id),
			]);
			return {
				...detail,
				messages: detail.messages.map((m) =>
					infos[m.id] ? { ...m, sidekick: infos[m.id] } : m,
				),
			};
		},

		rename: (id: string, title: string) =>
			http.patch<ConversationSummary>(endpoints.conversations.byId(id), { title }),

		delete: (id: string) => http.delete<void>(endpoints.conversations.byId(id)),

		addMessage: (
			conversationId: string,
			msg: {
				role: string;
				content: string;
				sqlCode?: string | null;
				sqlResponse?: string | null;
			},
		) =>
			// Callers pass the camelCase shape the chat UI works in; the API speaks snake_case, so the rename happens here
			// rather than at every call site.
			http.post<{ id: string }>(endpoints.conversations.messages(conversationId), {
				role: msg.role,
				content: msg.content,
				sql_code: msg.sqlCode ?? null,
				sql_response: msg.sqlResponse ?? null,
			}),
	};
};

export type ConversationService = ReturnType<typeof createConversationService>;

export const conversationService = createConversationService(appHttp);
