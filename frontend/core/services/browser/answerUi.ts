// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const answerUiBrowserService = {
	streamOpenUi: (body: unknown, signal?: AbortSignal | null) =>
		sendHttpRequest(legacyEndpoints.answerUi.streamOpenUi(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
			signal,
		}),
	getOpenUiAnswer: (messageId: string | number) =>
		sendHttpRequest(legacyEndpoints.answerUi.getOpenUiAnswer(messageId)),
	streamOiu: (body: unknown, signal?: AbortSignal | null) =>
		sendHttpRequest(legacyEndpoints.answerUi.streamOiu(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
			signal,
		}),
	getOiuAnswer: (messageId: string | number, signal?: AbortSignal | null) =>
		sendHttpRequest(legacyEndpoints.answerUi.getOiuAnswer(messageId), { signal }),
};
