// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const chatBrowserService = {
	getSuggestions: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.chatBrowser.getSuggestions(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	judgeAnswer: (messageId: string | number, body: unknown) =>
		sendHttpRequest(legacyEndpoints.chatBrowser.judgeAnswer(messageId), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	listAgents: () =>
		sendHttpRequest(legacyEndpoints.chatBrowser.listAgents(), { cache: 'no-store' }),
	getProactivePrompts: () =>
		sendHttpRequest(legacyEndpoints.chatBrowser.getProactivePrompts(), { cache: 'no-store' }),
	listModels: () =>
		sendHttpRequest(legacyEndpoints.chatBrowser.listModels(), { cache: 'no-store' }),
};
