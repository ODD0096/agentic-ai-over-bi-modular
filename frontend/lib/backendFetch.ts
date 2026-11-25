// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { BACKEND_RETRY, fetchWithRetry } from '@core/http/retry';
import { sendHttpRequest } from '@core/http/client';

/**
 * One hop to the Python API that never turns a dropped connection into a bare 500 (screen audit 20 Nov 2026: the
 * transient 500s on /api/packs/admin and /api/me/profile were the API restarting while the admin console was open).
 * The retry policy lives in `core/http/retry`; the route handlers keep calling this with the same signature.
 *
 * When the API still cannot be reached the caller gets `null` from `fetchBackend` and answers with `backendUnavailable()`:
 * a 503 with a sentence it can show, never a stack trace.
 */
export const backendUnavailable = (): Response =>
	new Response(
		JSON.stringify({
			error: 'The service is restarting or unreachable. Try again in a moment.',
		}),
		{
			status: 503,
			headers: {
				'Content-Type': 'application/json',
				'Cache-Control': 'private, no-store',
				'Retry-After': '2',
			},
		},
	);

export const fetchBackend = (url: string, init: RequestInit): Promise<Response | null> =>
	fetchWithRetry(sendHttpRequest, url, init, BACKEND_RETRY);
