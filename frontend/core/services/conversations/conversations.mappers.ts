// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { ChatMessage, Conversation, SidekickInfo } from '@/types/chat';

export type ConversationSummary = {
	id: string;
	title: string;
	created_at: string;
	updated_at: string;
};

export type ConversationDetail = ConversationSummary & {
	messages: Array<{
		id: string;
		conversation_id: string;
		role: 'user' | 'assistant';
		content: string;
		sql_code: string | null;
		sql_response: string | null;
		created_at: string;
		/** the Sidekick's steps and waiting card for this answer (ADR-21), joined in by `get` */
		sidekick?: SidekickInfo;
	}>;
};

export function toMessage(msg: ConversationDetail['messages'][number]): ChatMessage {
	return {
		id: msg.id,
		role: msg.role,
		content: msg.content,
		sql: msg.sql_code ?? undefined,
		sqlResponse: msg.sql_response ?? undefined,
		sidekick: msg.sidekick,
		timestamp: new Date(msg.created_at).getTime(),
	};
}

export function toConversation(detail: ConversationDetail): Conversation {
	return {
		id: detail.id,
		title: detail.title,
		createdAt: new Date(detail.created_at).getTime(),
		messages: detail.messages.map(toMessage),
	};
}
