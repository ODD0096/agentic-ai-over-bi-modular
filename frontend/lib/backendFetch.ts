// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * One hop to the Python API that never turns a dropped connection into a bare 500 (screen audit 20 Nov 2026: the
 * transient 500s on /api/packs/admin and /api/me/profile were the API restarting while the admin console was open —
 * `fetch` threw, the route handler had no answer and Next replied 500 with no body).
 *
 * A read (GET/HEAD) is tried again twice with a short pause, because it changes nothing; a write is never repeated.
 * When the API still cannot be reached the caller gets a 503 with a sentence it can show, never a stack trace.
 */
const RETRY_DELAYS_MS = [250, 750];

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

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export async function fetchBackend(url: string, init: RequestInit): Promise<Response | null> {
	const method = (init.method ?? 'GET').toUpperCase();
	const retries = method === 'GET' || method === 'HEAD' ? RETRY_DELAYS_MS : [];
	for (let attempt = 0; ; attempt += 1) {
		try {
			const res = await fetch(url, init);
			// a gateway between us and the API answering while it restarts: the same transient case
			if ((res.status === 502 || res.status === 503) && attempt < retries.length) {
				await pause(retries[attempt]);
				continue;
			}
			return res;
		} catch {
			if (attempt >= retries.length) return null;
			await pause(retries[attempt]);
		}
	}
}
