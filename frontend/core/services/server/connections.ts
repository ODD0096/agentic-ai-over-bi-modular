import 'server-only';

// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * Server reads of the connections API that more than one component makes in
 * the same render.
 *
 * Import these from server components only — `cache()` is React's per-request
 * memo, and it has nothing to memoize in a browser.
 */

import { cache } from 'react';

import { getCurrentSession } from '@/auth/auth-guards';
import { buildInternalIdentityHeaders } from '@lib/internalIdentity';
import { sendHttpRequest } from '@core/http/client';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

/**
 * Whether connections come from `CONNECTION_STRINGS` rather than the UI.
 *
 * Four server components ask: the settings layout shapes its nav by it, and
 * the section index, the Connections page and Semantic Compilation each
 * decide what to render or where to redirect. A layout and the page inside it
 * render in one pass, so without this they asked the backend the same
 * question twice per navigation — `cache()` collapses that to once, and every
 * caller in the pass is answered from the same read, which is also what stops
 * two of them from disagreeing.
 */
export const readConnectionsEnvSource = cache(async (): Promise<boolean> => {
	// signed as the person rendering (roadmap spec 0.4): the backend refuses a call that names nobody, and the shared
	// API client cannot name anyone on the server
	const session = await getCurrentSession();
	if (!session) return false;
	try {
		const res = await sendHttpRequest(`${PYTHON_API_URL}/api/connections/source`, {
			headers: {
				Accept: 'application/json',
				...buildInternalIdentityHeaders(session.user.id),
			},
			cache: 'no-store',
		});
		// a failed read counts as "not from the environment": the UI then shows the Connections page
		if (!res.ok) return false;
		return (await res.json()) === true;
	} catch {
		return false;
	}
});

/** How many connections the person's organisation has in the UI (signed, as above); 0 when the read fails. */
export const readConnectionCount = cache(async (): Promise<number> => {
	const session = await getCurrentSession();
	if (!session) return 0;
	try {
		const res = await sendHttpRequest(`${PYTHON_API_URL}/api/connections`, {
			headers: {
				Accept: 'application/json',
				...buildInternalIdentityHeaders(session.user.id),
			},
			cache: 'no-store',
		});
		if (!res.ok) return 0;
		const body = (await res.json()) as { count?: number };
		return typeof body.count === 'number' ? body.count : 0;
	} catch {
		return 0;
	}
});
