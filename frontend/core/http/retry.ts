// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { HttpMethod, RetryPolicy } from './types';

/**
 * The policy for one hop to the Python API that must not turn a dropped connection into a bare 500 (screen audit of
 * 20 Nov 2026: the transient 500s were the API restarting while the console was open). A read changes nothing, so it is
 * tried again twice after a short pause; a write is never repeated.
 */
export const BACKEND_RETRY: RetryPolicy = {
	delaysMs: [250, 750],
	methods: ['GET', 'HEAD'],
	statuses: [502, 503],
};

export const NO_RETRY: RetryPolicy = { delaysMs: [], methods: [], statuses: [] };

type FetchLike = (url: string, init: RequestInit) => Promise<Response>;

const pause = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * `fetch` with the retry policy. Resolves with the last answer, or `null` when the server could not be reached at all
 * (or the caller aborted), so the caller decides what to tell the person.
 */
export async function fetchWithRetry(
	doFetch: FetchLike,
	url: string,
	init: RequestInit,
	policy: RetryPolicy,
): Promise<Response | null> {
	const method = (init.method ?? 'GET').toUpperCase() as HttpMethod;
	const delays = policy.methods.includes(method) ? policy.delaysMs : [];
	for (let attempt = 0; ; attempt += 1) {
		try {
			const res = await doFetch(url, init);
			if (policy.statuses.includes(res.status) && attempt < delays.length) {
				await pause(delays[attempt]);
				continue;
			}
			return res;
		} catch {
			if (init.signal?.aborted || attempt >= delays.length) return null;
			await pause(delays[attempt]);
		}
	}
}
