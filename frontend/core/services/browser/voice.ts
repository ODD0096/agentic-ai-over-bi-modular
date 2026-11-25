// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const voiceBrowserService = {
	getConfig: () => sendHttpRequest(legacyEndpoints.voice.getConfig(), { cache: 'no-store' }),
	startSession: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.voice.startSession(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	endSession: (id: string | number) =>
		sendHttpRequest(legacyEndpoints.voice.endSession(id), { method: 'POST' }),
	getGreeting: (voice: string | number, slug: string | number) =>
		sendHttpRequest(legacyEndpoints.voice.getGreeting(voice, slug)),
	transcribe: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.voice.transcribe(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
};
