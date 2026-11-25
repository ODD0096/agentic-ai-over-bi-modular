// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const profileBrowserService = {
	get: () => sendHttpRequest(legacyEndpoints.profile.get(), { cache: 'no-store' }),
	listMemories: () =>
		sendHttpRequest(legacyEndpoints.profile.listMemories(), { cache: 'no-store' }),
	changeMemory: (scope: string | number, id: string | number, options: RequestInit) =>
		sendHttpRequest(legacyEndpoints.profile.changeMemory(scope, id), {
			...options,
			headers: { 'Content-Type': 'application/json' },
		}),
	update: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.profile.get(), {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	learn: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.profile.learn(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	saveAgent: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.profile.saveAgent(), {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
};
