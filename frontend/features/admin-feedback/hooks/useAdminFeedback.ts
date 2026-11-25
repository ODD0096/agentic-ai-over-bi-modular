// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query';
import { queryKeys } from '@core/query/keys';
import {
	adminFeedbackService,
	type FeedbackFilter,
} from '@core/services/adminFeedback/adminFeedback.service';

export const feedbackQuery = (userId: string, filter: FeedbackFilter) =>
	queryOptions({
		queryKey: queryKeys.adminFeedback.list(userId, filter),
		queryFn: ({ signal }) => adminFeedbackService.list(filter, signal),
		staleTime: 30_000,
	});

export const useSaveFeedbackTriage = (userId: string, messageId: string) => {
	const client = useQueryClient();
	return useMutation({
		mutationFn: ({ status, note }: { status: string; note: string }) =>
			adminFeedbackService.triage(messageId, status, note),
		onSuccess: () =>
			client.invalidateQueries({ queryKey: queryKeys.adminFeedback.all(userId) }),
	});
};
