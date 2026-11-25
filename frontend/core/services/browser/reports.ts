// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const reportsBrowserService = {
	listPrompts: () =>
		sendHttpRequest(legacyEndpoints.reports.listPrompts(), { cache: 'no-store' }),
	createPrompt: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.reports.listPrompts(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	listDesignedDecks: () =>
		sendHttpRequest(legacyEndpoints.reports.listDesignedDecks(), { cache: 'no-store' }),
	list: () => sendHttpRequest(legacyEndpoints.reports.list(), { cache: 'no-store' }),
	createSchedule: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.reports.createSchedule(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	startDesignedDeck: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.reports.listDesignedDecks(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
};
