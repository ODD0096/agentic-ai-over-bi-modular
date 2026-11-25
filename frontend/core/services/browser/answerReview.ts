// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const answerReviewBrowserService = {
	getRatings: (ids: string | number) =>
		sendHttpRequest(legacyEndpoints.answerReview.getRatings(ids), { cache: 'no-store' }),
	saveRating: (messageId: string | number, body: unknown) =>
		sendHttpRequest(legacyEndpoints.answerReview.saveRating(messageId), {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	getRubric: () =>
		sendHttpRequest(legacyEndpoints.answerReview.getRubric(), { cache: 'no-store' }),
	listSkillEvaluations: () =>
		sendHttpRequest(legacyEndpoints.answerReview.listSkillEvaluations(), { cache: 'no-store' }),
	runSkillEvaluation: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.answerReview.runSkillEvaluation(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	listCriteria: () =>
		sendHttpRequest(legacyEndpoints.answerReview.listCriteria(), { cache: 'no-store' }),
};
