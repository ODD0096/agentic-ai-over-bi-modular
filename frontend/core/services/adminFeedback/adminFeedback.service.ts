// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http';

export type FeedbackFilter = '' | 'up' | 'down';
export type FeedbackItem = {
	message_id: string;
	who: string;
	thumb: 'up' | 'down' | null;
	scores: Record<string, number> | null;
	comment: string | null;
	question: string | null;
	answer: string | null;
	updated_at: string;
	/** the administrator's triage (AI governance): wrong, hallucination, dismissed or fixed, with a note */
	triage: { status: string; note: string | null } | null;
};

export const createAdminFeedbackService = (http: HttpClient) => ({
	list: async (filter: FeedbackFilter, signal?: AbortSignal) => {
		const { items } = await http.get<{ items: FeedbackItem[] }>(
			endpoints.adminFeedback.list(),
			{
				cache: 'no-store',
				query: { thumb: filter || undefined },
				signal,
			},
		);
		return items;
	},
	triage: (id: string, status: string, note: string) =>
		http.put<unknown>(endpoints.adminFeedback.triage(id), { status, note }),
});

export const adminFeedbackService = createAdminFeedbackService(appHttp);
